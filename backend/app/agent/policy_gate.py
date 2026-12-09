"""Deterministic Trade Execution Policy Gate mirroring the Solana Anchor PolicyGuard PDA."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from app.engine.forensics import (
    MAX_ALLOWED_SLIPPAGE_BPS,
    ForensicDossier,
    PolicyThresholds,
    Verdict,
)
from app.engine.grounding import GroundingAuditResult

if TYPE_CHECKING:
    from app.storage import TailGuardStore


class TradeProposal(BaseModel):
    token_address: str
    pool_address: str = ""
    side: str = "buy"  # "buy" | "sell" | "hedge"
    amount_usd: float = Field(gt=0)
    wallet_address: str = ""
    slippage_bps: int = Field(default=100, ge=1, le=10000)


class PolicyDecision(BaseModel):
    approved: bool
    decision: str  # "APPROVED" | "REQUIRE_CONFIRMATION" | "REJECTED"
    action: str = "ALLOW"  # "ALLOW" | "REQUIRE_CONFIRMATION" | "BLOCK"
    confirmation_required: bool = False
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    enforced_verdict: Verdict
    trade_amount_usd: float
    slippage_bps: int = 100
    max_slippage_bps: int = MAX_ALLOWED_SLIPPAGE_BPS
    daily_spent_usd: float
    remaining_daily_cap_usd: float
    kill_switch_active: bool
    evaluated_at: datetime
    decision_hash: str


class PolicyGate:
    """Hard deterministic gatekeeper.

    Even if an LLM is prompt-injected or hallucinates, NO trade can pass this gate
    unless CoinGecko forensic metrics, grounding audit, and spend caps ALL pass.
    """

    def __init__(
        self,
        policy: PolicyThresholds | None = None,
        store: TailGuardStore | None = None,
    ) -> None:
        self.policy = policy or PolicyThresholds()
        self._store = store
        self._daily_spend_by_date: dict[str, float] = {}

    def _today_key(self) -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d")

    @property
    def daily_spent_usd(self) -> float:
        key = self._today_key()
        mem = self._daily_spend_by_date.get(key, 0.0)
        if self._store is not None:
            persisted = self._store.get_daily_spend(key, "global")
            return round(max(mem, persisted), 2)
        return round(mem, 2)

    def update_policy(self, new_policy: PolicyThresholds) -> PolicyThresholds:
        self.policy = new_policy
        return self.policy

    def set_kill_switch(self, active: bool) -> PolicyThresholds:
        self.policy = self.policy.model_copy(update={"kill_switch_active": active})
        return self.policy

    def record_execution(self, amount_usd: float, wallet_key: str = "global") -> float:
        key = self._today_key()
        self._daily_spend_by_date[key] = self._daily_spend_by_date.get(key, 0.0) + amount_usd
        if self._store is not None:
            return self._store.add_daily_spend(key, amount_usd, wallet_key=wallet_key)
        return self.daily_spent_usd

    def reset_daily_spend(self) -> None:
        self._daily_spend_by_date[self._today_key()] = 0.0

    def for_request(
        self,
        policy: PolicyThresholds | None = None,
        *,
        onchain_daily_spent_usd: float | None = None,
    ) -> PolicyGate:
        """Create an isolated request-scoped PolicyGate without mutating the global singleton."""
        scoped = PolicyGate(policy=policy or self.policy.model_copy())
        today = self._today_key()
        baseline_spent = self.daily_spent_usd
        if onchain_daily_spent_usd is not None and math.isfinite(onchain_daily_spent_usd):
            baseline_spent = max(baseline_spent, max(0.0, float(onchain_daily_spent_usd)))
        scoped._daily_spend_by_date[today] = baseline_spent
        return scoped

    def evaluate_trade(
        self,
        proposal: TradeProposal,
        dossier: ForensicDossier,
        grounding: GroundingAuditResult | None = None,
    ) -> PolicyDecision:
        reasons: list[str] = []
        warnings: list[str] = []
        spent = self.daily_spent_usd
        remaining = max(0.0, round(self.policy.daily_spend_cap_usd - spent, 2))

        if not math.isfinite(proposal.amount_usd) or proposal.amount_usd <= 0:
            reasons.append("INVALID_TRADE_AMOUNT: Trade size must be a finite positive USD amount.")

        # 1. Kill-switch check
        if self.policy.kill_switch_active:
            reasons.append("KILL_SWITCH_ACTIVE: Emergency policy kill-switch is engaged.")

        # 1b. Slippage limit applies to ALL swaps (buy and hedge), using single source of truth
        max_slippage = min(self.policy.max_slippage_bps, MAX_ALLOWED_SLIPPAGE_BPS)
        if proposal.slippage_bps <= 0:
            reasons.append("INVALID_SLIPPAGE: Slippage tolerance must be at least 1 bps (0.01%).")
        elif proposal.slippage_bps > max_slippage:
            reasons.append(
                f"SLIPPAGE_TOO_HIGH: {proposal.slippage_bps} bps ({proposal.slippage_bps / 100:.2f}%) "
                f"exceeds policy maximum of {max_slippage} bps ({max_slippage / 100:.2f}%)."
            )

        # 2. Allow defensive hedge/sell unless kill switch or slippage fails, strictly enforce buy guards
        is_defensive = proposal.side.lower() in ("sell", "hedge")

        if not is_defensive:
            if dossier.verdict == Verdict.BLOCK:
                block_detail = ", ".join(dossier.hard_block_reasons) or f"safety_score={dossier.safety_score}"
                reasons.append(f"FORENSICS_BLOCK: Token blocked by CoinGecko forensics ({block_detail}).")
            elif dossier.verdict == Verdict.UNKNOWN:
                reasons.append(
                    "UNKNOWN_RISK_BLOCK: Risk status is UNKNOWN due to missing, stale, or contradictory evidence. "
                    "Execution fails closed."
                )
            elif dossier.verdict == Verdict.CAUTION:
                warn_codes = ", ".join(f.title for f in dossier.flags[:4]) or "elevated risk"
                warnings.append(
                    f"Confirmation required: forensic checks raised warnings ({warn_codes}). "
                    "Review findings and consider reducing trade size."
                )

            if dossier.assessment and dossier.assessment.contradiction_detected and not any(
                "SOURCE_CONTRADICTION" in r or "UNKNOWN_RISK_BLOCK" in r or "FORENSICS_BLOCK" in r
                for r in reasons
            ):
                reasons.append(
                    "SOURCE_CONTRADICTION_BLOCK: Contradictory security data detected across CoinGecko and Solana RPC."
                )

            # Data freshness enforcement for buy entries
            if dossier.freshness_status == "stale":
                reasons.append(
                    f"STALE_DATA_BLOCK: CoinGecko market data is stale "
                    f"({dossier.data_freshness_seconds or 0:.0f}s old; policy max {self.policy.max_data_age_seconds}s). "
                    "Refresh audit before executing."
                )
            elif dossier.freshness_status == "unknown":
                reasons.append(
                    "FRESHNESS_UNKNOWN_BLOCK: Source data timestamp is unknown. "
                    "Fresh CoinGecko receipts are required before buy execution."
                )

            if grounding is not None:
                if grounding.prompt_injection_detected:
                    reasons.append(
                        "PROMPT_INJECTION_BLOCK: Adversarial prompt-injection attempt detected."
                    )
                if grounding.enforced_verdict == Verdict.BLOCK and "FORENSICS_BLOCK" not in " ".join(reasons):
                    reasons.append("GROUNDING_BLOCK: Enforced verdict is BLOCK.")
                # Any ungrounded numeric claim or critical contradiction blocks automatic execution
                if any(m.severity == "CRITICAL" for m in grounding.mismatches):
                    reasons.append(
                        "CRITICAL_HALLUCINATION_BLOCK: AI reasoner output contradicted verified CoinGecko facts."
                    )
                elif grounding.hallucination_detected:
                    warnings.append(
                        "Grounding warning: AI summary diverged from raw CoinGecko data; "
                        "deterministic override summary enforced."
                    )

            # 3. Max single trade size
            if math.isfinite(proposal.amount_usd) and proposal.amount_usd > self.policy.max_trade_size_usd:
                reasons.append(
                    f"MAX_TRADE_EXCEEDED: Requested ${proposal.amount_usd:,.2f} exceeds "
                    f"per-trade cap ${self.policy.max_trade_size_usd:,.2f}."
                )

            # 4. Daily spend cap
            if math.isfinite(proposal.amount_usd) and (spent + proposal.amount_usd) > self.policy.daily_spend_cap_usd:
                reasons.append(
                    f"DAILY_CAP_EXCEEDED: ${spent:,.2f} spent + ${proposal.amount_usd:,.2f} exceeds "
                    f"daily cap ${self.policy.daily_spend_cap_usd:,.2f}."
                )

        approved = len(reasons) == 0
        confirmation_required = approved and len(warnings) > 0
        if not approved:
            decision_label = "REJECTED"
            action_label = "BLOCK"
        elif confirmation_required:
            decision_label = "REQUIRE_CONFIRMATION"
            action_label = "REQUIRE_CONFIRMATION"
        else:
            decision_label = "APPROVED"
            action_label = "ALLOW"

        now = datetime.now(UTC)
        canonical = json.dumps(
            {
                "approved": approved,
                "action": action_label,
                "token": proposal.token_address,
                "side": proposal.side,
                "amount_usd": proposal.amount_usd if math.isfinite(proposal.amount_usd) else 0.0,
                "slippage_bps": proposal.slippage_bps,
                "dossier_hash": dossier.dossier_hash,
                "reasons": reasons,
                "warnings": warnings,
                "ts": now.isoformat(),
            },
            sort_keys=True,
        )
        decision_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

        return PolicyDecision(
            approved=approved,
            decision=decision_label,
            action=action_label,
            confirmation_required=confirmation_required,
            reasons=reasons,
            warnings=warnings,
            enforced_verdict=dossier.verdict,
            trade_amount_usd=round(proposal.amount_usd, 2) if math.isfinite(proposal.amount_usd) else 0.0,
            slippage_bps=proposal.slippage_bps,
            max_slippage_bps=max_slippage,
            daily_spent_usd=spent,
            remaining_daily_cap_usd=remaining,
            kill_switch_active=self.policy.kill_switch_active,
            evaluated_at=now,
            decision_hash=decision_hash,
        )

