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
    "X-Blockchain-Ids": "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1,solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization, Content-Encoding, Accept-Encoding",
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
        action_url = f"{base}/api/actions/tailguard/{d.token_address}"

        badge = "ALLOW" if d.verdict == Verdict.ALLOW else (
            "CAUTION" if d.verdict == Verdict.CAUTION else "BLOCKED"
        )
        blocking_titles = [f.title for f in d.flags if f.hard_block]
        blocks_note = (
            f" | Blocked by: {', '.join(blocking_titles)}"
            if blocking_titles
            else ""
        )
        description = (
            f"CoinGecko Analyst Forensics ({len(d.receipts)} receipts): "
            f"Score {d.safety_score}/100 ({d.risk_tier.value}) | "
            f"Liq ${d.metrics.liquidity_usd:,.0f} | "
            f"Non-LP Top10 {d.metrics.non_lp_top_10_pct:.1f}% | "
            f"Sell-Only Top-Trader Flow ${d.metrics.zero_cost_dump_total_usd:,.0f}"
            f"{blocks_note}."
        )

        actions: list[dict[str, Any]] = []
        kill_switch = scout.policy_gate.policy.kill_switch_active
        if d.verdict != Verdict.BLOCK and not kill_switch:
            actions.append(
                {
                    "label": f"Guarded Buy $25 {d.symbol}",
                    "href": f"{action_url}?mode=buy&amount_usd=25&slippage_bps=100",
                }
            )
            actions.append(
                {
                    "label": f"Guarded Buy $100 {d.symbol}",
                    "href": f"{action_url}?mode=buy&amount_usd=100&slippage_bps=100",
                }
            )

        if not kill_switch:
            actions.append(
                {
                    "label": f"Defensive Hedge $50 to {h.target_symbol} (RWA)",
                    "href": f"{action_url}?mode=hedge&amount_usd=50&slippage_bps=100",
                }
            )
        actions.append(
            {
                "label": "Record Forensic Receipt on Solana Devnet (Anchor)",
                "href": f"{action_url}?mode=log_audit&amount_usd=0",
            }
        )

        payload = {
            "type": "action",
            "icon": BLINK_ICON_URL,
            "title": f"TailGuard: {d.symbol} ({badge}, {d.safety_score}/100)",
            "description": description,
            "label": f"TailGuard {d.verdict.value}",
            "disabled": False,
            "links": {"actions": actions},
            "meta": {
                "dossier_hash": d.dossier_hash,
                "verdict": d.verdict.value,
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
        amount_usd: float = Query(default=25.0, ge=0.0),
        slippage_bps: int = Query(default=100, ge=1, le=MAX_ALLOWED_SLIPPAGE_BPS),
    ) -> JSONResponse:
        mint = validate_solana_pubkey(token_address, "token_address")
        account = validate_solana_pubkey(body.account, "account")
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
                    "transaction": unsigned.transaction_base64,
                    "message": (
                        f"Prepared Solana Devnet Anchor receipt ({unsigned.instruction}) for "
                        f"{d.symbol} [{d.verdict.value}, hash={d.dossier_hash}]."
                    ),
                },
                headers=ACTIONS_HEADERS,
            )

        if mode == "hedge":
            res = await jupiter.prepare_guarded_swap(
                policy_gate=scout.policy_gate,
                dossier=d,
                amount_usd=max(1.0, amount_usd),
                user_public_key=account,
                side="hedge",
                output_mint_override=h.target_solana_mint,
                slippage_bps=slippage_bps,
            )
            if not res.approved or not res.swap_transaction_base64:
                raise HTTPException(status_code=403 if not res.approved else 502, detail=res.message)
            return JSONResponse(
                content={
                    "transaction": res.swap_transaction_base64,
                    "message": f"Defensive RWA Hedge -> {h.target_name} ({h.target_symbol}): {res.message}",
                },
                headers=ACTIONS_HEADERS,
            )

        # mode == "buy" — strictly gated by PolicyGate (cannot bypass BLOCK even via direct POST!)
        res = await jupiter.prepare_guarded_swap(
            policy_gate=scout.policy_gate,
            dossier=d,
            amount_usd=max(1.0, amount_usd),
            user_public_key=account,
            side="buy",
            slippage_bps=slippage_bps,
        )
        if not res.approved:
            raise HTTPException(status_code=403, detail=res.message)
        if not res.swap_transaction_base64:
            raise HTTPException(status_code=502, detail=res.message)

        return JSONResponse(
            content={
                "transaction": res.swap_transaction_base64,
                "message": res.message,
            },
            headers=ACTIONS_HEADERS,
        )

    return router

