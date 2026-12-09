"""Phase 3: Position-Level What-If Trade Risk Simulator for Autonomous Solana Agents.

Evaluates a proposed Solana trade BEFORE any transaction is prepared or executed:
1. Position size relative to pool liquidity
2. Real Jupiter route quote & price impact (ONLY when policy/freshness allow; never fabricated)
3. Slippage constraints (single source of truth <= 500 bps)
4. Liquidity adequacy
5. Deterministic token security findings
6. Non-LP holder concentration (when reliably available)
7. Data freshness & evidence coverage
8. PolicyGate compliance

INVARIANT: This simulator NEVER signs or executes a swap (`swap_executed` is always False),
NEVER treats spot price as a quote, and fails closed when mandatory data is stale/unavailable.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.agent.policy_gate import PolicyDecision, PolicyGate, TradeProposal
from app.engine.forensics import (
    MAX_ALLOWED_SLIPPAGE_BPS,
    ForensicDossier,
    RiskFlag,
    RiskTier,
    StructuredRiskAssessment,
    Verdict,
)
from app.engine.grounding import GroundingAuditResult
from app.security import sanitize_error_message
from app.solana.jupiter import USDC_MINT, JupiterRouter


class SimulationOutcome(StrEnum):
    ALLOW = "ALLOW"
    WARN = "WARN"
    BLOCK = "BLOCK"
    UNKNOWN = "UNKNOWN"


class MaxAcceptableRisk(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class TradeSimulationRequest(BaseModel):
    token_address: str = Field(min_length=32, max_length=60)
    amount_usd: float = Field(gt=0, le=100_000)
    quote_currency: str = Field(default="USDC")
    max_slippage_bps: int = Field(default=100, ge=1, le=MAX_ALLOWED_SLIPPAGE_BPS)
    max_acceptable_risk: MaxAcceptableRisk = Field(default=MaxAcceptableRisk.MEDIUM)
    min_liquidity_usd: float | None = Field(default=None, ge=5_000, le=100_000_000)
    wallet_address: str = ""
    include_jupiter_quote: bool = True


class PositionLiquidityCheck(BaseModel):
    pool_liquidity_usd: float
    min_liquidity_policy_usd: float
    position_size_usd: float
    position_to_liquidity_pct: float | None = None
    adequacy: str  # "ADEQUATE" | "THIN" | "INSUFFICIENT" | "UNKNOWN"
    note: str


class SimulationQuotePreview(BaseModel):
    status: str  # "available" | "unavailable" | "skipped_policy_blocked" | "skipped_stale_or_unknown" | "skipped_disabled"
    source: str = "Jupiter /quote (read-only preview)"
    input_mint: str = USDC_MINT
    output_mint: str = ""
    in_amount_usd: float = 0.0
    out_amount_atomic: str | None = None
    out_amount_ui: float | None = None
    estimated_price_impact_pct: float | None = None
    slippage_bps: int = 100
    route_labels: list[str] = Field(default_factory=list)
    route_hops: int = 0
    quoted_at: datetime | None = None
    quote_age_seconds: float | None = None
    note: str = ""


class TradeSimulationResult(BaseModel):
    outcome: SimulationOutcome
    execution_preparation_allowed: bool
    swap_executed: bool = False
    token_address: str
    symbol: str
    name: str
    pool_address: str
    dex: str
    intended_amount_usd: float
    quote_currency: str
    max_slippage_bps: int
    max_acceptable_risk: MaxAcceptableRisk
    position_liquidity: PositionLiquidityCheck
    quote_preview: SimulationQuotePreview
    spot_reference_price_usd: float | None = None
    spot_reference_note: str
    slippage_status: str  # "PASS" | "WARN_IMPACT_NEAR_LIMIT" | "FAIL_EXCEEDS_POLICY" | "FAIL_IMPACT_EXCEEDS_SLIPPAGE"
    holder_concentration_pct: float | None = None
    holder_concentration_status: str  # "PASS" | "WARN" | "FAIL" | "UNKNOWN"
    relevant_findings: list[RiskFlag] = Field(default_factory=list)
    data_coverage: float = Field(ge=0.0, le=1.0)
    confidence: str
    data_freshness: str
    data_missing_sources: list[str] = Field(default_factory=list)
    policy_decision: PolicyDecision
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    assessment: StructuredRiskAssessment | None = None
    simulated_at: datetime


_RISK_RANK: dict[RiskTier, int] = {
    RiskTier.LOW: 0,
    RiskTier.MEDIUM: 1,
    RiskTier.HIGH: 2,
    RiskTier.CRITICAL: 3,
}
_ACCEPTABLE_MAX_RANK: dict[MaxAcceptableRisk, int] = {
    MaxAcceptableRisk.LOW: 0,
    MaxAcceptableRisk.MEDIUM: 1,
    MaxAcceptableRisk.HIGH: 2,
}


class TradeRiskSimulator:
    """Position-level deterministic risk evaluator with real read-only Jupiter quote previews."""

    def __init__(self, jupiter: JupiterRouter | None = None) -> None:
        self.jupiter = jupiter or JupiterRouter()

    async def simulate(
        self,
        *,
        dossier: ForensicDossier,
        policy_gate: PolicyGate,
        amount_usd: float,
        max_slippage_bps: int = 100,
        max_acceptable_risk: MaxAcceptableRisk = MaxAcceptableRisk.MEDIUM,
        quote_currency: str = "USDC",
        min_liquidity_override: float | None = None,
        wallet_address: str = "",
        grounding: GroundingAuditResult | None = None,
        include_jupiter_quote: bool = True,
        now: datetime | None = None,
    ) -> TradeSimulationResult:
        sim_now = now or datetime.now(UTC)
        reasons: list[str] = []
        warnings: list[str] = []

        # Request-scoped policy copy with optional stricter min_liquidity_usd floor
        effective_policy = policy_gate.policy
        if min_liquidity_override is not None and math.isfinite(min_liquidity_override):
            clamped_min_liq = max(5_000.0, float(min_liquidity_override))
            effective_policy = effective_policy.model_copy(
                update={"min_liquidity_usd": clamped_min_liq}
            )
        scoped_gate = policy_gate.for_request(policy=effective_policy)

        # 1. PolicyGate evaluation
        proposal = TradeProposal(
            token_address=dossier.token_address,
            pool_address=dossier.pool_address,
            side="buy",
            amount_usd=amount_usd,
            wallet_address=wallet_address,
            slippage_bps=max_slippage_bps,
        )
        policy_decision = scoped_gate.evaluate_trade(proposal, dossier, grounding)
        if not policy_decision.approved:
            reasons.extend(policy_decision.reasons)
        warnings.extend(policy_decision.warnings)

        # 2. Data coverage, freshness, and mandatory evidence status
        missing_sources = list(dossier.data_missing_sources)
        assessment = dossier.assessment
        data_coverage = assessment.evidence_coverage if assessment else (
            1.0 if not missing_sources else round(max(0.0, 1.0 - (len(missing_sources) / 6.0)), 2)
        )
        confidence = assessment.confidence if assessment else (
            "LOW" if dossier.freshness_status != "fresh" else "HIGH"
        )
        data_freshness = (assessment.data_freshness if assessment else dossier.freshness_status).upper()
        mandatory_data_missing = (
            dossier.freshness_status != "fresh"
            or "token_info" in missing_sources
            or dossier.verdict == Verdict.UNKNOWN
            or (assessment is not None and assessment.verdict == "UNKNOWN")
            or (assessment is not None and assessment.contradiction_detected)
        )

        # 3. Position size relative to available pool liquidity & liquidity adequacy
        liq = dossier.metrics.liquidity_usd if math.isfinite(dossier.metrics.liquidity_usd) else 0.0
        min_liq_policy = effective_policy.min_liquidity_usd
        pos_to_liq_pct: float | None = None
        if liq <= 0:
            adequacy = "UNKNOWN" if any(f.code == "INVALID_LIQUIDITY_DATA" for f in dossier.flags) else "INSUFFICIENT"
            liq_note = f"Pool reserve is ${liq:,.2f}; position-to-liquidity ratio cannot be computed."
            reasons.append(f"INSUFFICIENT_LIQUIDITY: Pool liquidity (${liq:,.2f}) is below minimum (${min_liq_policy:,.2f}).")
        else:
            pos_to_liq_pct = round((amount_usd / liq) * 100.0, 3)
            if liq < min_liq_policy:
                adequacy = "INSUFFICIENT"
                liq_note = (
                    f"Pool liquidity (${liq:,.2f}) is below policy minimum (${min_liq_policy:,.2f}); "
                    f"trade represents {pos_to_liq_pct:.2f}% of pool."
                )
                if not any("LOW_LIQUIDITY" in r or "INSUFFICIENT_LIQUIDITY" in r for r in reasons):
                    reasons.append(
                        f"MIN_LIQUIDITY_POLICY_BREACH: Pool reserve ${liq:,.2f} < required ${min_liq_policy:,.2f}."
                    )
            elif pos_to_liq_pct >= 10.0:
                adequacy = "INSUFFICIENT"
                liq_note = (
                    f"Intended trade (${amount_usd:,.2f}) is {pos_to_liq_pct:.2f}% of total pool liquidity "
                    f"(${liq:,.2f}), creating severe slippage/exit risk."
                )
                reasons.append(
                    f"POSITION_TOO_LARGE_FOR_POOL: Trade is {pos_to_liq_pct:.2f}% of pool liquidity (hard limit 10%)."
                )
            elif pos_to_liq_pct >= 2.0:
                adequacy = "THIN"
                liq_note = (
                    f"Trade represents {pos_to_liq_pct:.2f}% of pool liquidity (${liq:,.2f}); "
                    "expect elevated price impact."
                )
                warnings.append(
                    f"Thin liquidity relative to order size ({pos_to_liq_pct:.2f}% of pool reserve)."
                )
            else:
                adequacy = "ADEQUATE"
                liq_note = (
                    f"Trade represents {pos_to_liq_pct:.2f}% of pool liquidity (${liq:,.2f}), "
                    f"above policy minimum (${min_liq_policy:,.2f})."
                )

        position_liquidity = PositionLiquidityCheck(
            pool_liquidity_usd=round(liq, 2),
            min_liquidity_policy_usd=round(min_liq_policy, 2),
            position_size_usd=round(amount_usd, 2),
            position_to_liquidity_pct=pos_to_liq_pct,
            adequacy=adequacy,
            note=liq_note,
        )

        # 4. Holder concentration status
        if "top_holders" in missing_sources:
            holder_pct: float | None = None
            holder_status = "UNKNOWN"
            warnings.append("Top-holder distribution unavailable (not treated as decentralized).")
        else:
            eff_top10 = (
                dossier.metrics.non_lp_top_10_pct
                if dossier.metrics.non_lp_top_10_pct > 0
                else dossier.metrics.top_10_holder_pct
            )
            holder_pct = round(eff_top10, 2)
            if any(f.code in ("WHALE_CONCENTRATION", "SINGLE_WHALE_DOMINANCE") for f in dossier.flags):
                holder_status = "FAIL"
            elif eff_top10 > effective_policy.max_top10_non_lp_pct:
                holder_status = "WARN"
            else:
                holder_status = "PASS"

        # 5. Risk appetite check (max_acceptable_risk applies to observed/warning risks, not UNKNOWN data gaps)
        observed_flags = [f for f in dossier.flags if f.category.value != "UNKNOWN"]
        observed_only_severity = max(
            (f.severity for f in observed_flags),
            key=lambda s: _RISK_RANK[s],
            default=RiskTier.LOW,
        )
        if _RISK_RANK[observed_only_severity] > _ACCEPTABLE_MAX_RANK[max_acceptable_risk]:
            reasons.append(
                f"RISK_TOLERANCE_EXCEEDED: Observed risk severity {observed_only_severity.value} exceeds "
                f"configured max acceptable risk {max_acceptable_risk.value}."
            )

        # 6. Slippage baseline check
        max_policy_slip = min(effective_policy.max_slippage_bps, MAX_ALLOWED_SLIPPAGE_BPS)
        slippage_status = "PASS"
        if max_slippage_bps > max_policy_slip or max_slippage_bps <= 0:
            slippage_status = "FAIL_EXCEEDS_POLICY"

        # 7. Real Jupiter Quote Preview (ONLY when policy approved & data fresh; NEVER fabricate!)
        quote_preview: SimulationQuotePreview
        if not include_jupiter_quote:
            quote_preview = SimulationQuotePreview(
                status="skipped_disabled",
                output_mint=dossier.token_address,
                in_amount_usd=round(amount_usd, 2),
                slippage_bps=max_slippage_bps,
                note="Jupiter quote preview was disabled for this simulation.",
            )
        elif mandatory_data_missing:
            quote_preview = SimulationQuotePreview(
                status="skipped_stale_or_unknown",
                output_mint=dossier.token_address,
                in_amount_usd=round(amount_usd, 2),
                slippage_bps=max_slippage_bps,
                note="Skipped Jupiter quote: mandatory forensic data is stale, missing, or contradictory (fail-closed).",
            )
        elif not policy_decision.approved or reasons:
            quote_preview = SimulationQuotePreview(
                status="skipped_policy_blocked",
                output_mint=dossier.token_address,
                in_amount_usd=round(amount_usd, 2),
                slippage_bps=max_slippage_bps,
                note="Skipped Jupiter quote: proposed trade is already blocked by PolicyGate or simulator risk rules.",
            )
        elif dossier.token_address == USDC_MINT:
            quote_preview = SimulationQuotePreview(
                status="skipped_disabled",
                output_mint=dossier.token_address,
                in_amount_usd=round(amount_usd, 2),
                slippage_bps=max_slippage_bps,
                note="Input and output token are both USDC; no swap route needed.",
            )
        else:
            amount_atomic = max(1, round(amount_usd * 1_000_000))
            try:
                q = await self.jupiter.get_quote(
                    input_mint=USDC_MINT,
                    output_mint=dossier.token_address,
                    amount_atomic=amount_atomic,
                    slippage_bps=max_slippage_bps,
                )
                out_ui: float | None = None
                if dossier.decimals >= 0:
                    try:
                        out_ui = round(int(q.out_amount) / (10**dossier.decimals), 6)
                    except (TypeError, ValueError, OverflowError):
                        out_ui = None
                q_age = max(0.0, round((sim_now - q.quoted_at).total_seconds(), 1))
                route_hops = len(q.raw_quote.get("routePlan") or []) or len(q.route_labels)
                quote_preview = SimulationQuotePreview(
                    status="available",
                    output_mint=q.output_mint,
                    in_amount_usd=round(amount_usd, 2),
                    out_amount_atomic=q.out_amount,
                    out_amount_ui=out_ui,
                    estimated_price_impact_pct=q.price_impact_pct,
                    slippage_bps=max_slippage_bps,
                    route_labels=q.route_labels,
                    route_hops=route_hops,
                    quoted_at=q.quoted_at,
                    quote_age_seconds=q_age,
                    note=(
                        "Live Jupiter route quote preview only (no swap executed; "
                        "actual on-chain execution output may differ)."
                    ),
                )

                # Validate real price impact against configured slippage tolerance
                max_slip_pct = max_slippage_bps / 100.0
                if abs(q.price_impact_pct) > max_slip_pct:
                    slippage_status = "FAIL_IMPACT_EXCEEDS_SLIPPAGE"
                    reasons.append(
                        f"PRICE_IMPACT_EXCEEDS_SLIPPAGE: Jupiter estimated price impact "
                        f"({q.price_impact_pct:.2f}%) exceeds max slippage ({max_slip_pct:.2f}%)."
                    )
                elif abs(q.price_impact_pct) >= max_slip_pct * 0.7:
                    slippage_status = "WARN_IMPACT_NEAR_LIMIT"
                    warnings.append(
                        f"Jupiter price impact ({q.price_impact_pct:.2f}%) is close to your "
                        f"{max_slip_pct:.2f}% slippage limit."
                    )
            except Exception as exc:
                quote_preview = SimulationQuotePreview(
                    status="unavailable",
                    output_mint=dossier.token_address,
                    in_amount_usd=round(amount_usd, 2),
                    slippage_bps=max_slippage_bps,
                    note=(
                        f"Jupiter quote unavailable (price impact not fabricated): "
                        f"{sanitize_error_message(exc)}"
                    ),
                )
                warnings.append(
                    "Jupiter route quote unavailable; execution price impact could not be verified."
                )

        # 8. Final Simulation Outcome (ALLOW | WARN | BLOCK | UNKNOWN)
        has_observed_block = any(
            f.hard_block
            and f.code
            not in (
                "DATA_UNAVAILABLE_SECURITY",
                "DATA_UNAVAILABLE_FORENSICS",
                "DATA_FRESHNESS_UNKNOWN",
                "ONCHAIN_RPC_UNAVAILABLE",
            )
            for f in dossier.flags
        )
        only_unknown_forensics = (
            assessment is not None
            and assessment.verdict == "UNKNOWN"
            and assessment.observed_risk_count == 0
            and not has_observed_block
        )
        hard_trade_prefixes = (
            "KILL_SWITCH_ACTIVE",
            "SLIPPAGE_TOO_HIGH",
            "MAX_TRADE_EXCEEDED",
            "DAILY_CAP_EXCEEDED",
            "POSITION_TOO_LARGE_FOR_POOL",
            "MIN_LIQUIDITY_POLICY_BREACH",
            "INSUFFICIENT_LIQUIDITY",
            "PRICE_IMPACT_EXCEEDS_SLIPPAGE",
            "RISK_TOLERANCE_EXCEEDED",
            "PROMPT_INJECTION_BLOCK",
            "CRITICAL_HALLUCINATION_BLOCK",
        )
        if not only_unknown_forensics:
            hard_trade_prefixes = ("FORENSICS_BLOCK", *hard_trade_prefixes)

        has_hard_trade_block = any(
            any(prefix in r for prefix in hard_trade_prefixes)
            for r in reasons
        )

        if has_observed_block or has_hard_trade_block:
            outcome = SimulationOutcome.BLOCK
        elif mandatory_data_missing:
            outcome = SimulationOutcome.UNKNOWN
            if not any("STALE" in r or "FRESHNESS" in r or "UNKNOWN" in r or "CONTRADICTION" in r for r in reasons):
                reasons.append(
                    "MANDATORY_DATA_UNAVAILABLE: Mandatory forensic or freshness evidence is missing/stale; "
                    "execution preparation fails closed."
                )
        elif reasons:
            outcome = SimulationOutcome.BLOCK
        elif warnings or quote_preview.status == "unavailable":
            outcome = SimulationOutcome.WARN
        else:
            outcome = SimulationOutcome.ALLOW

        # Strict fail-closed rule: preparation allowed ONLY when ALLOW/WARN, policy approved, and data fresh
        execution_preparation_allowed = (
            outcome in (SimulationOutcome.ALLOW, SimulationOutcome.WARN)
            and policy_decision.approved
            and not mandatory_data_missing
            and len(reasons) == 0
        )

        spot_price = (
            dossier.metrics.price_usd
            if (math.isfinite(dossier.metrics.price_usd) and dossier.metrics.price_usd > 0)
            else None
        )
        spot_note = (
            f"CoinGecko spot reference is ${spot_price:,.6f} per {dossier.symbol} "
            "(informational reference only, never treated as a Jupiter execution quote)."
            if spot_price is not None
            else "Spot reference price unavailable."
        )

        return TradeSimulationResult(
            outcome=outcome,
            execution_preparation_allowed=execution_preparation_allowed,
            swap_executed=False,
            token_address=dossier.token_address,
            symbol=dossier.symbol,
            name=dossier.name,
            pool_address=dossier.pool_address,
            dex=dossier.dex,
            intended_amount_usd=round(amount_usd, 2),
            quote_currency=quote_currency.upper(),
            max_slippage_bps=max_slippage_bps,
            max_acceptable_risk=max_acceptable_risk,
            position_liquidity=position_liquidity,
            quote_preview=quote_preview,
            spot_reference_price_usd=spot_price,
            spot_reference_note=spot_note,
            slippage_status=slippage_status,
            holder_concentration_pct=holder_pct,
            holder_concentration_status=holder_status,
            relevant_findings=dossier.flags,
            data_coverage=data_coverage,
            confidence=confidence,
            data_freshness=data_freshness,
            data_missing_sources=missing_sources,
            policy_decision=policy_decision,
            reasons=list(dict.fromkeys(reasons)),
            warnings=list(dict.fromkeys(warnings)),
            assessment=assessment,
            simulated_at=sim_now,
        )
