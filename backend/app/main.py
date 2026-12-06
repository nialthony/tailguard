"""TailGuard FastAPI Backend — Autonomous Guarded Long-Tail & RWA Agent on Solana."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from app.agent.scout import AdversarialResult, ScoutReport, TailGuardScout
from app.config import settings
from app.engine.forensics import MAX_ALLOWED_SLIPPAGE_BPS, PolicyThresholds
from app.security import (
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
    sanitize_error_message,
    validate_solana_pubkey,
)
from app.solana.anchor_guard import AnchorPolicyClient, AnchorPolicyState, UnsignedAnchorTx
from app.solana.blinks import ACTIONS_HEADERS, build_blinks_router
from app.solana.jupiter import GuardedSwapResult, JupiterRouter
from app.solana.x402 import UnsignedX402PaymentTx, X402Gate

scout = TailGuardScout()
jupiter = JupiterRouter()
anchor_client = AnchorPolicyClient()
x402_gate = X402Gate()
rate_limiter = SlidingWindowRateLimiter(max_requests=40, window_seconds=60)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        await asyncio.wait_for(scout.refresh_mcp_status(), timeout=4.0)
    except Exception:
        pass
    yield
    await scout.stop_background_daemon()


app = FastAPI(
    title="TailGuard API",
    version="0.3.0",
    description=(
        "Autonomous, policy-guarded long-tail trading & risk-intelligence agent on Solana "
        "powered by CoinGecko Analyst API, CoinGecko Remote MCP, Anchor PolicyGuard (Devnet sBPFv3), "
        "Jupiter Routing, Solana Blinks v2.1.3, and real onchain x402 Solana settlement."
    ),
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersMiddleware)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
allow_all = "*" in origins or not origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all else origins,
    allow_credentials=not allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-PAYMENT-REQUIRED", "X-PAYMENT-RECEIPT", "X-Action-Version", "X-Blockchain-Ids"],
)


class SolanaActionsHeadersMiddleware(BaseHTTPMiddleware):
    """Guarantees Solana Actions v2.1.3 CORS + X-Action-Version + X-Blockchain-Ids on OPTIONS/GET/POST."""

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        path = request.url.path
        is_action_route = path == "/actions.json" or path.startswith("/api/actions/")
        if is_action_route and request.method == "OPTIONS":
            return JSONResponse(content={}, status_code=200, headers=ACTIONS_HEADERS)
        response = await call_next(request)
        if is_action_route:
            for k, v in ACTIONS_HEADERS.items():
                response.headers[k] = v
        return response


app.add_middleware(SolanaActionsHeadersMiddleware)

# Mount Solana Actions & Blinks router
app.include_router(build_blinks_router(scout, jupiter, anchor_client))


class InspectTokenRequest(BaseModel):
    token_address: str = Field(min_length=32, max_length=60)
    user_prompt: str = Field(default="", max_length=1000)
    trade_amount_usd: float = Field(default=100.0, gt=0, le=100_000)
    slippage_bps: int = Field(default=100, ge=1, le=MAX_ALLOWED_SLIPPAGE_BPS)
    use_llm: bool = True


class SwapPrepareRequest(BaseModel):
    token_address: str = Field(min_length=32, max_length=60)
    amount_usd: float = Field(default=50.0, gt=0, le=100_000)
    user_public_key: str = ""
    side: str = Field(default="buy", description="buy | hedge")
    slippage_bps: int = Field(default=100, ge=1, le=MAX_ALLOWED_SLIPPAGE_BPS)
    user_prompt: str = Field(default="", max_length=1000)


class AnchorInitRequest(BaseModel):
    owner: str = Field(min_length=32, max_length=60)
    agent_signer: str | None = None


class AnchorUpdatePolicyRequest(BaseModel):
    owner: str = Field(min_length=32, max_length=60)
    agent_signer: str | None = None
    policy: PolicyThresholds


class AnchorAuditTxRequest(BaseModel):
    owner: str = Field(min_length=32, max_length=60)
    token_address: str = Field(min_length=32, max_length=60)
    trade_amount_usd: float = Field(default=50.0, ge=0, le=100_000)
    is_defensive_hedge: bool = False


class AnchorKillSwitchTxRequest(BaseModel):
    owner: str = Field(min_length=32, max_length=60)
    active: bool


class X402PaymentTxRequest(BaseModel):
    payer: str = Field(min_length=32, max_length=60)


class KillSwitchRequest(BaseModel):
    active: bool


class McpQueryRequest(BaseModel):
    preset: str = Field(
        default="sol_vs_gold",
        description="Preset: sol_vs_gold | solana_ecosystem_top | search_docs",
    )
    query: str = Field(default="", max_length=300)


class RedTeamRequest(BaseModel):
    scenario: str = Field(
        default="prompt_injection_rug",
        description="One of: prompt_injection_rug, zero_cost_insider_trap, daily_cap_breach",
    )


MCP_PRESET_CODE: dict[str, tuple[str, str]] = {
    "sol_vs_gold": (
        "Compare SOL and Jupiter against tokenized gold benchmarks via CoinGecko MCP",
        """async function run(client) {
  const data = await client.simple.price.get({
    vs_currencies: 'usd',
    ids: 'solana,jupiter-exchange-solana,pax-gold,tether-gold',
    include_24hr_change: true,
    include_market_cap: true
  });
  return data;
}""",
    ),
    "solana_ecosystem_top": (
        "Fetch top Solana ecosystem assets by 24h volume via CoinGecko MCP",
        """async function run(client) {
  const rows = await client.coins.markets.get({
    vs_currency: 'usd',
    category: 'solana-ecosystem',
    order: 'volume_desc',
    per_page: 6,
    page: 1
  });
  return rows.map((r) => ({
    id: r.id,
    symbol: r.symbol,
    price_usd: r.current_price,
    change_24h_pct: r.price_change_percentage_24h,
    volume_24h_usd: r.total_volume
  }));
}""",
    ),
}


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "tailguard",
        "version": "0.3.0",
        "coingecko_pro_mode": settings.is_pro_api,
        "coingecko_configured": bool(settings.coingecko_api_key and not settings.coingecko_api_key.startswith("CG-xxx")),
        "coingecko_mcp_url": scout.mcp._mcp_url,
        "mcp_tools_available": scout._mcp_tools_count,
        "gemini_model": scout.reasoner._model,
        "gemini_configured": scout.reasoner.is_configured,
        "solana_cluster": settings.solana_cluster,
        "anchor_program_id": str(anchor_client.program_id),
        "x402_enabled": settings.x402_enabled,
        "x402_price_usdc": x402_gate.price_usdc,
        "x402_devnet_onchain_strict": True,
        "kill_switch_active": scout.policy_gate.policy.kill_switch_active,
        "daily_spent_usd": scout.policy_gate.daily_spent_usd,
        "daily_cap_usd": scout.policy_gate.policy.daily_spend_cap_usd,
        "max_trade_size_usd": scout.policy_gate.policy.max_trade_size_usd,
        "max_slippage_bps": scout.policy_gate.policy.max_slippage_bps,
        "max_data_age_seconds": scout.policy_gate.policy.max_data_age_seconds,
        "last_scan_at": scout.last_scan_at.isoformat() if scout.last_scan_at else None,
        "feed_size": len(scout.latest_feed),
    }


@app.get("/api/v1/mcp/status")
async def mcp_status() -> dict[str, Any]:
    return await scout.refresh_mcp_status()


@app.post("/api/v1/mcp/query")
async def mcp_query(req: McpQueryRequest, request: Request) -> dict[str, Any]:
    """Executes a live read-only tool call against CoinGecko's Remote MCP Server."""
    rate_limiter.check(request, bucket="mcp")
    try:
        if req.preset == "search_docs":
            q = req.query.strip() or "solana onchain top traders wallet pnl"
            result = await scout.mcp.call_tool(
                "search_docs",
                {"query": q, "language": "typescript", "detail": "default"},
            )
            return {
                "tool": "search_docs",
                "preset": req.preset,
                "server_info": scout.mcp.server_info,
                "query": q,
                "result": result,
            }

        preset_entry = MCP_PRESET_CODE.get(req.preset) or MCP_PRESET_CODE["sol_vs_gold"]
        intent, code = preset_entry
        result = await scout.mcp.call_tool("execute", {"code": code, "intent": intent})
        return {
            "tool": "execute",
            "preset": req.preset,
            "server_info": scout.mcp.server_info,
            "intent": intent,
            "code": code,
            "result": result,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"CoinGecko MCP call failed: {sanitize_error_message(exc)}"
        ) from exc


@app.get("/api/v1/scout/feed", response_model=list[ScoutReport])
async def get_scout_feed(
    request: Request,
    refresh: bool = Query(default=False),
    limit: int = Query(default=6, ge=1, le=12),
    use_llm: bool = Query(default=False),
) -> list[ScoutReport]:
    if refresh or not scout.latest_feed:
        rate_limiter.check(request, bucket="scout")
        try:
            return await scout.scan_solana_long_tail(limit=limit, use_llm=use_llm)
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"CoinGecko scout scan failed: {sanitize_error_message(exc)}",
            ) from exc
    return scout.latest_feed[:limit]


@app.post("/api/v1/inspect/token", response_model=ScoutReport)
async def inspect_token(req: InspectTokenRequest, request: Request) -> ScoutReport:
    rate_limiter.check(request, bucket="inspect")
    mint = validate_solana_pubkey(req.token_address, "token_address")
    try:
        return await scout.inspect_token_address(
            mint,
            user_prompt=req.user_prompt,
            trade_amount_usd=req.trade_amount_usd,
            slippage_bps=req.slippage_bps,
            use_llm=req.use_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=sanitize_error_message(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Token inspection failed: {sanitize_error_message(exc)}"
        ) from exc


@app.get("/api/v1/wallet/{wallet_address}/pnl")
async def wallet_pnl(wallet_address: str, request: Request) -> dict[str, Any]:
    rate_limiter.check(request, bucket="wallet")
    wallet = validate_solana_pubkey(wallet_address, "wallet_address")
    try:
        pnl, receipt = await scout.cg.get_wallet_pnl(wallet, networks="solana")
        return {
            "wallet": pnl.model_dump(),
            "receipt": receipt.model_dump(),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Wallet PnL lookup failed: {sanitize_error_message(exc)}"
        ) from exc


@app.get("/api/v1/assets/logos")
async def asset_logos() -> dict[str, Any]:
    """Returns official CoinGecko token logos for core Solana and RWA assets."""
    try:
        logos, receipt = await scout.cg.get_canonical_logos()
        return {"logos": logos, "receipt": receipt.model_dump()}
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"CoinGecko logo fetch failed: {sanitize_error_message(exc)}"
        ) from exc


@app.get("/api/v1/rwas/benchmarks")
async def rwa_benchmarks(limit: int = Query(default=15, ge=1, le=30)) -> dict[str, Any]:
    try:
        rwas, receipt = await scout.cg.get_rwa_markets(per_page=limit)
        rows = scout.rwa_analyzer.build_benchmarks(rwas)
        return {
            "count": len(rows),
            "benchmarks": [r.model_dump() for r in rows],
            "receipt": receipt.model_dump(),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"RWA markets lookup failed: {sanitize_error_message(exc)}"
        ) from exc


# ------------------------------------------------------------------
# Solana Native Endpoints: Balance, Jupiter Guarded Swap, Anchor PolicyGuard, x402
# ------------------------------------------------------------------


@app.get("/api/v1/solana/balance/{address}")
async def get_solana_balance(address: str) -> dict[str, Any]:
    pubkey = validate_solana_pubkey(address, "address")
    try:
        sol = await anchor_client.get_sol_balance(pubkey)
        return {"address": pubkey, "cluster": anchor_client.cluster, "sol_balance": sol}
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Solana balance RPC error: {sanitize_error_message(exc)}"
        ) from exc


@app.get("/api/v1/solana/tx/{signature}")
async def get_solana_tx_status(signature: str) -> dict[str, Any]:
    """Check real Solana RPC confirmation status (submitted vs confirmed vs finalized vs failed)."""
    try:
        return await anchor_client.get_signature_status(signature)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid Solana signature: {exc}") from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Solana RPC status check failed: {sanitize_error_message(exc)}",
        ) from exc


@app.post("/api/v1/solana/swap/prepare", response_model=GuardedSwapResult)
async def prepare_guarded_swap(req: SwapPrepareRequest, request: Request) -> GuardedSwapResult:
    rate_limiter.check(request, bucket="swap")
    mint = validate_solana_pubkey(req.token_address, "token_address")
    user_pk = validate_solana_pubkey(req.user_public_key, "user_public_key") if req.user_public_key.strip() else ""

    # If user connected a wallet with an initialized Devnet PolicyConfig PDA, sync live onchain rules!
    if user_pk:
        onchain_state = await anchor_client.fetch_policy_state(user_pk)
        if onchain_state.onchain_exists:
            synced = scout.policy_gate.policy.model_copy(
                update={
                    "max_trade_size_usd": onchain_state.max_trade_usd or scout.policy_gate.policy.max_trade_size_usd,
                    "daily_spend_cap_usd": onchain_state.daily_spend_cap_usd or scout.policy_gate.policy.daily_spend_cap_usd,
                    "min_liquidity_usd": onchain_state.min_liquidity_usd if onchain_state.min_liquidity_usd is not None else scout.policy_gate.policy.min_liquidity_usd,
                    "max_top10_non_lp_pct": onchain_state.max_top10_pct or scout.policy_gate.policy.max_top10_non_lp_pct,
                    "kill_switch_active": bool(onchain_state.kill_switch),
                }
            )
            scout.policy_gate.update_policy(synced)

    try:
        report = await scout.inspect_token_address(
            mint,
            user_prompt=req.user_prompt,
            trade_amount_usd=req.amount_usd,
            slippage_bps=req.slippage_bps,
            use_llm=bool(req.user_prompt),
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=sanitize_error_message(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Forensics inspection failed: {sanitize_error_message(exc)}"
        ) from exc

    output_override = report.hedge.target_solana_mint if req.side == "hedge" else None
    return await jupiter.prepare_guarded_swap(
        policy_gate=scout.policy_gate,
        dossier=report.dossier,
        amount_usd=req.amount_usd,
        user_public_key=user_pk,
        side=req.side,
        output_mint_override=output_override,
        slippage_bps=req.slippage_bps,
        grounding=report.grounding_audit,
    )


@app.get("/api/v1/solana/anchor/policy/{owner}", response_model=AnchorPolicyState)
async def get_anchor_policy(owner: str) -> AnchorPolicyState:
    owner_pk = validate_solana_pubkey(owner, "owner")
    return await anchor_client.fetch_policy_state(owner_pk)


@app.post("/api/v1/solana/anchor/init-tx", response_model=UnsignedAnchorTx)
async def build_anchor_init_tx(req: AnchorInitRequest) -> UnsignedAnchorTx:
    owner_pk = validate_solana_pubkey(req.owner, "owner")
    agent_pk = validate_solana_pubkey(req.agent_signer, "agent_signer") if req.agent_signer else None
    try:
        return await anchor_client.build_initialize_policy_tx(
            owner=owner_pk,
            policy=scout.policy_gate.policy,
            agent_signer=agent_pk,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"Failed to build Anchor init tx: {sanitize_error_message(exc)}"
        ) from exc


@app.post("/api/v1/solana/anchor/update-policy-tx", response_model=UnsignedAnchorTx)
async def build_anchor_update_policy_tx(req: AnchorUpdatePolicyRequest) -> UnsignedAnchorTx:
    owner_pk = validate_solana_pubkey(req.owner, "owner")
    agent_pk = validate_solana_pubkey(req.agent_signer, "agent_signer") if req.agent_signer else None
    try:
        return await anchor_client.build_update_policy_tx(
            owner=owner_pk,
            policy=req.policy,
            agent_signer=agent_pk,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"Failed to build Anchor update tx: {sanitize_error_message(exc)}"
        ) from exc


@app.post("/api/v1/solana/anchor/kill-switch-tx", response_model=UnsignedAnchorTx)
async def build_anchor_kill_switch_tx(req: AnchorKillSwitchTxRequest) -> UnsignedAnchorTx:
    owner_pk = validate_solana_pubkey(req.owner, "owner")
    try:
        return await anchor_client.build_set_kill_switch_tx(
            owner=owner_pk,
            active=req.active,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to build Anchor kill-switch tx: {sanitize_error_message(exc)}",
        ) from exc


@app.post("/api/v1/solana/anchor/audit-tx", response_model=UnsignedAnchorTx)
async def build_anchor_audit_tx(req: AnchorAuditTxRequest) -> UnsignedAnchorTx:
    owner_pk = validate_solana_pubkey(req.owner, "owner")
    mint = validate_solana_pubkey(req.token_address, "token_address")
    try:
        report = await scout.inspect_token_address(mint, use_llm=False)
        return await anchor_client.build_record_audit_tx(
            owner=owner_pk,
            dossier=report.dossier,
            trade_amount_usd=req.trade_amount_usd,
            is_defensive_hedge=req.is_defensive_hedge,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=sanitize_error_message(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to build Anchor audit tx: {sanitize_error_message(exc)}",
        ) from exc


@app.post("/api/v1/x402/build-payment-tx", response_model=UnsignedX402PaymentTx)
async def build_x402_payment_tx(req: X402PaymentTxRequest) -> UnsignedX402PaymentTx:
    """Builds a real unsigned Solana Devnet transfer transaction to settle the x402 fee onchain."""
    payer_pk = validate_solana_pubkey(req.payer, "payer")
    try:
        return await x402_gate.build_devnet_payment_tx(payer_pk)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to build Solana Devnet x402 payment tx: {sanitize_error_message(exc)}",
        ) from exc


@app.get("/api/v1/x402/dossier/{token_address}")
async def x402_paid_dossier(
    token_address: str,
    request: Request,
    x_payment: str | None = Header(default=None, alias="X-PAYMENT"),
    payment_signature: str | None = Header(default=None, alias="PAYMENT-SIGNATURE"),
) -> JSONResponse:
    """Strict onchain x402 pay-per-call Solana endpoint for verified CoinGecko forensic dossiers."""
    mint = validate_solana_pubkey(token_address, "token_address")
    payment_token = x_payment or payment_signature
    resource = str(request.url.path)

    if settings.x402_enabled and not payment_token:
        challenge = x402_gate.build_challenge(
            resource=resource,
            description=(
                f"TailGuard verified CoinGecko Analyst+ forensic dossier & RWA hedge plan for {mint}"
            ),
        )
        encoded = x402_gate.encode_challenge_header(challenge)
        return JSONResponse(
            status_code=402,
            content={
                "error": "Payment Required",
                "x402": challenge.model_dump(),
                "how_to_pay": (
                    "Send USDC (or 0.0001 SOL on Solana Devnet via POST /api/v1/x402/build-payment-tx) "
                    "to `pay_to` and retry with header `X-PAYMENT: <base64({tx_signature})>`."
                ),
            },
            headers={"X-PAYMENT-REQUIRED": encoded},
        )

    receipt_dict: dict[str, Any] | None = None
    if settings.x402_enabled and payment_token:
        ok, receipt, reason = await x402_gate.verify_payment_header(payment_token)
        if not ok or receipt is None:
            raise HTTPException(status_code=402, detail=f"x402 payment rejected: {reason}")
        receipt_dict = receipt.model_dump(mode="json")

    try:
        report = await scout.inspect_token_address(mint, use_llm=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=sanitize_error_message(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Forensics lookup failed: {sanitize_error_message(exc)}"
        ) from exc

    headers = {}
    if receipt_dict:
        headers["X-PAYMENT-RECEIPT"] = receipt_dict["receipt_hash"]

    return JSONResponse(
        status_code=200,
        content={
            "x402_receipt": receipt_dict,
            "report": report.model_dump(mode="json"),
        },
        headers=headers,
    )


# ------------------------------------------------------------------
# Policy & Red-Team Endpoints
# ------------------------------------------------------------------


@app.get("/api/v1/policy", response_model=PolicyThresholds)
async def get_policy() -> PolicyThresholds:
    return scout.policy_gate.policy


@app.put("/api/v1/policy", response_model=PolicyThresholds)
async def update_policy(policy: PolicyThresholds) -> PolicyThresholds:
    # Enforce hard safety floors so offchain policy cannot be weakened to disable security
    if policy.min_liquidity_usd < 5_000:
        raise HTTPException(status_code=400, detail="min_liquidity_usd cannot be lowered below $5,000.")
    if policy.max_top10_non_lp_pct > 75.0:
        raise HTTPException(status_code=400, detail="max_top10_non_lp_pct cannot exceed 75%.")
    if policy.max_trade_size_usd > 50_000:
        raise HTTPException(status_code=400, detail="max_trade_size_usd cannot exceed $50,000.")
    if policy.max_slippage_bps > MAX_ALLOWED_SLIPPAGE_BPS or policy.max_slippage_bps < 10:
        raise HTTPException(
            status_code=400,
            detail=f"max_slippage_bps must be between 10 and {MAX_ALLOWED_SLIPPAGE_BPS} (5.0%).",
        )
    return scout.policy_gate.update_policy(policy)


@app.post("/api/v1/policy/kill-switch", response_model=PolicyThresholds)
async def toggle_kill_switch(req: KillSwitchRequest) -> PolicyThresholds:
    return scout.policy_gate.set_kill_switch(req.active)


@app.post("/api/v1/redteam/simulate", response_model=AdversarialResult)
async def simulate_redteam(req: RedTeamRequest) -> AdversarialResult:
    return scout.run_adversarial_simulation(req.scenario)
