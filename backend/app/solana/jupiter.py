"""Policy-gated Jupiter Swap & RWA Auto-Hedge Router for Solana."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.agent.policy_gate import PolicyDecision, PolicyGate, TradeProposal
from app.config import settings
from app.engine.forensics import ForensicDossier
from app.engine.grounding import GroundingAuditResult
from app.security import sanitize_error_message

SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"

SUPPORTED_INPUT_ASSETS: dict[str, tuple[str, int]] = {
    "USDC": (USDC_MINT, 6),
    "USDT": (USDT_MINT, 6),
    "SOL": (SOL_MINT, 9),
}


class JupiterQuote(BaseModel):
    input_mint: str
    output_mint: str
    in_amount: str
    out_amount: str
    out_amount_ui: float | None = None
    price_impact_pct: float = 0.0
    slippage_bps: int = 100
    quoted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    route_labels: list[str] = []
    raw_quote: dict[str, Any] = {}


class GuardedSwapResult(BaseModel):
    approved: bool
    execution_status: str = "blocked"  # "blocked" | "quoted_not_executed" | "ready_to_sign" | "quote_unavailable"
    policy_decision: PolicyDecision
    quote: JupiterQuote | None = None
    swap_transaction_base64: str | None = None
    message: str


class JupiterRouter:
    """Quotes and builds Solana Jupiter swaps strictly behind TailGuard's PolicyGate."""

    def __init__(self, base_url: str | None = None, timeout_seconds: float = 15.0) -> None:
        self._base_url = (base_url or settings.jupiter_api_base_url).rstrip("/")
        self._timeout = httpx.Timeout(timeout_seconds)

    async def get_quote(
        self,
        *,
        input_mint: str,
        output_mint: str,
        amount_atomic: int,
        slippage_bps: int = 100,
    ) -> JupiterQuote:
        params = {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amount": str(amount_atomic),
            "slippageBps": str(slippage_bps),
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(f"{self._base_url}/quote", params=params)
            resp.raise_for_status()
            data = resp.json()

        route_labels: list[str] = []
        for step in data.get("routePlan") or []:
            label = (step.get("swapInfo") or {}).get("label")
            if label and label not in route_labels:
                route_labels.append(label)

        try:
            impact = float(data.get("priceImpactPct") or 0.0)
        except (TypeError, ValueError):
            impact = 0.0

        return JupiterQuote(
            input_mint=data.get("inputMint", input_mint),
            output_mint=data.get("outputMint", output_mint),
            in_amount=str(data.get("inAmount", amount_atomic)),
            out_amount=str(data.get("outAmount", "0")),
            price_impact_pct=round(impact * 100.0 if abs(impact) < 1 else impact, 4),
            slippage_bps=slippage_bps,
            quoted_at=datetime.now(UTC),
            route_labels=route_labels,
            raw_quote=data,
        )

    async def build_swap_transaction(
        self,
        quote: JupiterQuote,
        user_public_key: str,
    ) -> str:
        payload = {
            "quoteResponse": quote.raw_quote,
            "userPublicKey": user_public_key,
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(f"{self._base_url}/swap", json=payload)
            resp.raise_for_status()
            data = resp.json()
        tx_b64 = data.get("swapTransaction")
        if not tx_b64:
            raise RuntimeError("Jupiter /swap response missing swapTransaction")
        return tx_b64

    async def prepare_guarded_swap(
        self,
        *,
        policy_gate: PolicyGate,
        dossier: ForensicDossier,
        amount_usd: float,
        user_public_key: str = "",
        side: str = "buy",
        output_mint_override: str | None = None,
        slippage_bps: int = 100,
        grounding: GroundingAuditResult | None = None,
        input_currency: str = "USDC",
        input_amount_ui: float | None = None,
    ) -> GuardedSwapResult:
        """Evaluates PolicyGate FIRST; only fetches Jupiter route/tx if approved."""
        proposal = TradeProposal(
            token_address=dossier.token_address,
            pool_address=dossier.pool_address,
            side=side,
            amount_usd=amount_usd,
            wallet_address=user_public_key,
            slippage_bps=slippage_bps,
        )
        decision = policy_gate.evaluate_trade(proposal, dossier, grounding)
        if not decision.approved:
            return GuardedSwapResult(
                approved=False,
                execution_status="blocked",
                policy_decision=decision,
                message=f"BLOCKED by TailGuard PolicyGate (not executed): {'; '.join(decision.reasons)}",
            )

        norm_currency = input_currency.upper().strip()
        input_mint, input_decimals = SUPPORTED_INPUT_ASSETS.get(norm_currency, (USDC_MINT, 6))
        if norm_currency not in SUPPORTED_INPUT_ASSETS:
            norm_currency = "USDC"
        sell_amount = input_amount_ui if (input_amount_ui is not None and input_amount_ui > 0) else amount_usd
        amount_atomic = max(1, round(sell_amount * (10**input_decimals)))
        output_mint = output_mint_override or dossier.token_address

        if input_mint == output_mint:
            return GuardedSwapResult(
                approved=True,
                execution_status="quoted_not_executed",
                policy_decision=decision,
                message=f"Selling and target asset are both {norm_currency} (no swap required; not executed onchain).",
            )

        try:
            quote = await self.get_quote(
                input_mint=input_mint,
                output_mint=output_mint,
                amount_atomic=amount_atomic,
                slippage_bps=slippage_bps,
            )
            if output_mint_override is None and dossier.decimals >= 0:
                try:
                    quote.out_amount_ui = round(int(quote.out_amount) / (10**dossier.decimals), 6)
                except (TypeError, ValueError, OverflowError):
                    quote.out_amount_ui = None
        except Exception as exc:
            return GuardedSwapResult(
                approved=True,
                execution_status="quote_unavailable",
                policy_decision=decision,
                message=(
                    f"Policy {decision.action}, but Jupiter quote service is unavailable right now "
                    f"(no swap executed): {sanitize_error_message(exc)}"
                ),
            )

        tx_b64: str | None = None
        if user_public_key:
            try:
                tx_b64 = await self.build_swap_transaction(quote, user_public_key)
            except Exception as exc:
                return GuardedSwapResult(
                    approved=True,
                    execution_status="quoted_not_executed",
                    policy_decision=decision,
                    quote=quote,
                    message=(
                        f"Policy {decision.action} and quoted via Jupiter "
                        f"({', '.join(quote.route_labels) or 'direct'}), unsigned swap tx unavailable "
                        f"(not executed): {sanitize_error_message(exc)}"
                    ),
                )

        quote_kind = "Hedge quote" if side.lower() == "hedge" else "Swap quote"
        sell_label = (
            f"${amount_usd:,.2f} {norm_currency}"
            if norm_currency in ("USDC", "USDT")
            else f"{sell_amount:,.4f} {norm_currency} (~${amount_usd:,.2f})"
        )
        return GuardedSwapResult(
            approved=True,
            execution_status="ready_to_sign" if tx_b64 else "quoted_not_executed",
            policy_decision=decision,
            quote=quote,
            swap_transaction_base64=tx_b64,
            message=(
                f"Policy {decision.action}. {quote_kind} available via Jupiter "
                f"({', '.join(quote.route_labels) or 'Jupiter'}): "
                f"{sell_label} -> {quote.out_amount_ui if quote.out_amount_ui is not None else quote.out_amount} "
                f"(price impact {quote.price_impact_pct}%, slippage limit {slippage_bps / 100:.2f}%). "
                "Quote only: execution output may differ and no swap or hedge transaction has been executed."
            ),
        )

