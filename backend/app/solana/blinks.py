"""Solana Actions & Blinks router for 1-click guarded swaps, RWA hedges, and onchain audit logs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.agent.scout import TailGuardScout
from app.engine.forensics import MAX_ALLOWED_SLIPPAGE_BPS, Verdict
from app.security import sanitize_error_message, validate_solana_pubkey
from app.solana.anchor_guard import AnchorPolicyClient
from app.solana.jupiter import JupiterRouter

ACTIONS_HEADERS = {
    "X-Action-Version": "2.1.3",
    # Solana Devnet CAIP-2 ID ONLY (never advertise Mainnet for Devnet transactions)
    "X-Blockchain-Ids": "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
    "Access-Control-Allow-Headers": (
        "Content-Type, Authorization, Content-Encoding, Accept-Encoding, "
        "X-Accept-Action-Version, X-Accept-Blockchain-Ids"
    ),
    "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
}

BLINK_ICON_URL = "https://tailguard-web.vercel.app/brand/app-icon-192.png"


class ActionPostBody(BaseModel):
    account: str


def build_blinks_router(
    scout: TailGuardScout,
    jupiter: JupiterRouter,
    anchor_client: AnchorPolicyClient,
) -> APIRouter:
    router = APIRouter(tags=["Solana Blinks"])

    @router.get("/actions.json")
    async def actions_json() -> JSONResponse:
        payload = {
            "rules": [
                {"pathPattern": "/api/actions/tailguard/**", "apiPath": "/api/actions/tailguard/**"},
                {"pathPattern": "/inspect/*", "apiPath": "/api/actions/tailguard/*"},
            ]
        }
        return JSONResponse(content=payload, headers=ACTIONS_HEADERS)

    @router.options("/api/actions/tailguard/{token_address}")
    async def blink_options(token_address: str) -> JSONResponse:
        return JSONResponse(content={}, headers=ACTIONS_HEADERS)

    @router.get("/api/actions/tailguard/{token_address}")
    async def get_token_blink(token_address: str, request: Request) -> JSONResponse:
        mint = validate_solana_pubkey(token_address, "token_address")
        try:
            report = await scout.inspect_token_address(mint, use_llm=False)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=sanitize_error_message(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail=f"CoinGecko audit failed: {sanitize_error_message(exc)}"
            ) from exc

        d = report.dossier
        h = report.hedge
        base = str(request.base_url).rstrip("/")
        if request.headers.get("x-forwarded-proto") == "https" and base.startswith("http://"):
            base = "https://" + base[len("http://") :]
        action_url = f"{base}/api/actions/tailguard/{d.token_address}"

        is_stale_or_unknown = d.freshness_status != "fresh"
        badge = (
            "STALE"
            if d.freshness_status == "stale"
            else "FRESHNESS UNKNOWN"
            if d.freshness_status == "unknown"
            else "PASSED CHECKS"
            if d.verdict == Verdict.ALLOW
            else "CAUTION"
            if d.verdict == Verdict.CAUTION
            else "BLOCKED"
        )
        blocking_titles = [f.title for f in d.flags if f.hard_block]
        blocks_note = (
            f" | Blocked by: {', '.join(blocking_titles)}"
            if blocking_titles
            else ""
        )
        description = (
            f"Solana Devnet PolicyGuard Action | CoinGecko Analyst Forensics ({len(d.receipts)} receipts): "
            f"Score {d.safety_score}/100 ({badge}) | "
            f"Liq ${d.metrics.liquidity_usd:,.0f} | "
            f"Non-LP Top10 {d.metrics.non_lp_top_10_pct:.1f}% | "
            f"Sell-Only Top-Trader Flow ${d.metrics.zero_cost_dump_total_usd:,.0f}"
            f"{blocks_note}."
        )

        actions: list[dict[str, Any]] = []
        kill_switch = scout.policy_gate.policy.kill_switch_active
        if d.verdict != Verdict.BLOCK and not kill_switch and not is_stale_or_unknown:
            actions.append(
                {
                    "type": "transaction",
                    "label": f"Validate & Log $25 {d.symbol} (Devnet)",
                    "href": f"{action_url}?mode=buy&amount_usd=25&slippage_bps=100",
                }
            )
            actions.append(
                {
                    "type": "transaction",
                    "label": f"Validate & Log $100 {d.symbol} (Devnet)",
                    "href": f"{action_url}?mode=buy&amount_usd=100&slippage_bps=100",
                }
            )

        if not kill_switch:
            actions.append(
                {
                    "type": "transaction",
                    "label": f"Log Defensive Hedge Plan ($50 -> {h.target_symbol}, Devnet)",
                    "href": f"{action_url}?mode=hedge&amount_usd=50&slippage_bps=100",
                }
            )
        actions.append(
            {
                "type": "transaction",
                "label": "Record Forensic Receipt on Solana Devnet (Anchor)",
                "href": f"{action_url}?mode=log_audit&amount_usd=0",
            }
        )

        payload = {
            "type": "action",
            "icon": BLINK_ICON_URL,
            "title": f"TailGuard Devnet: {d.symbol} ({badge}, {d.safety_score}/100)",
            "description": description,
            "label": f"TailGuard {badge}",
            "disabled": False,
            "links": {"actions": actions},
            "meta": {
                "cluster": anchor_client.cluster,
                "dossier_hash": d.dossier_hash,
                "verdict": d.verdict.value,
                "freshness_status": d.freshness_status,
                "safety_score": d.safety_score,
                "hedge_target": h.target_symbol,
            },
        }
        return JSONResponse(content=payload, headers=ACTIONS_HEADERS)

    @router.post("/api/actions/tailguard/{token_address}")
    async def post_token_blink(
        token_address: str,
        body: ActionPostBody,
        mode: str = Query(default="buy"),
        amount_usd: float = Query(default=25.0, ge=0.0, le=100_000.0),
        slippage_bps: int = Query(default=100, ge=1, le=MAX_ALLOWED_SLIPPAGE_BPS),
    ) -> JSONResponse:
        from app.agent.policy_gate import TradeProposal

        if mode not in ("buy", "hedge", "log_audit"):
            raise HTTPException(status_code=400, detail=f"Unsupported action mode: {mode}")

        mint = validate_solana_pubkey(token_address, "token_address")
        account = validate_solana_pubkey(body.account, "account")

        # Sync caller's live Devnet PolicyConfig PDA if initialized (same guard as /swap/prepare)
        onchain_state = await anchor_client.fetch_policy_state(account)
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
                trade_amount_usd=max(1.0, amount_usd),
                slippage_bps=slippage_bps,
                use_llm=False,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail=f"CoinGecko audit failed: {sanitize_error_message(exc)}"
            ) from exc

        d = report.dossier
        h = report.hedge

        if mode == "log_audit":
            unsigned = await anchor_client.build_record_audit_tx(
                owner=account,
                dossier=d,
                trade_amount_usd=amount_usd,
                is_defensive_hedge=False,
            )
            return JSONResponse(
                content={
                    "type": "transaction",
                    "transaction": unsigned.transaction_base64,
                    "message": (
                        f"Prepared Solana Devnet Anchor receipt ({unsigned.instruction}) for "
                        f"{d.symbol} [verdict={d.verdict.value}, hash={d.dossier_hash}]."
                    ),
                },
                headers=ACTIONS_HEADERS,
            )

        # Both mode=buy and mode=hedge strictly pass PolicyGate and return Solana Devnet Anchor txs
        # (never Mainnet swap transactions).
        if amount_usd <= 0:
            raise HTTPException(status_code=400, detail="amount_usd must be greater than 0.")

        decision = scout.policy_gate.evaluate_trade(
            TradeProposal(
                token_address=d.token_address,
                pool_address=d.pool_address,
                side="hedge" if mode == "hedge" else "buy",
                amount_usd=amount_usd,
                wallet_address=account,
                slippage_bps=slippage_bps,
            ),
            d,
            report.grounding_audit,
        )
        if not decision.approved:
            raise HTTPException(
                status_code=403,
                detail=f"BLOCKED by TailGuard PolicyGate: {'; '.join(decision.reasons)}",
            )

        unsigned = await anchor_client.build_record_audit_tx(
            owner=account,
            dossier=d,
            trade_amount_usd=amount_usd,
            is_defensive_hedge=(mode == "hedge"),
        )
        action_desc = (
            f"Prepared Solana Devnet PolicyGuard receipt for defensive hedge plan -> {h.target_name} ({h.target_symbol})"
            if mode == "hedge"
            else f"Prepared Solana Devnet PolicyGuard execution receipt for {d.symbol} (${amount_usd:,.2f}, max slippage {slippage_bps / 100:.2f}%)"
        )
        return JSONResponse(
            content={
                "type": "transaction",
                "transaction": unsigned.transaction_base64,
                "message": f"{action_desc} [hash={d.dossier_hash}].",
            },
            headers=ACTIONS_HEADERS,
        )

    return router

