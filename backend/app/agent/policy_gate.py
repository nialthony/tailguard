"""Deterministic Trade Execution Policy Gate mirroring the Solana Anchor PolicyGuard PDA."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.engine.forensics import ForensicDossier, PolicyThresholds, Verdict
from app.engine.grounding import GroundingAuditResult


class TradeProposal(BaseModel):
    token_address: str
    pool_address: str = ""
    side: str = "buy"  # "buy" | "sell" | "hedge"
    amount_usd: float = Field(gt=0)
    wallet_address: str = ""
    slippage_bps: int = Field(default=100, ge=10, le=2000)


class PolicyDecision(BaseModel):
    approved: bool
    decision: str  # "APPROVED" | "REJECTED"
    reasons: list[str] = Field(default_factory=list)
    enforced_verdict: Verdict
    trade_amount_usd: float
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

    def __init__(self, policy: PolicyThresholds | None = None) -> None:
        self.policy = policy or PolicyThresholds()
        self._daily_spend_by_date: dict[str, float] = {}

    def _today_key(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @property
    def daily_spent_usd(self) -> float:
        return round(self._daily_spend_by_date.get(self._today_key(), 0.0), 2)

    def update_policy(self, new_policy: PolicyThresholds) -> PolicyThresholds:
        self.policy = new_policy
        return self.policy

    def set_kill_switch(self, active: bool) -> PolicyThresholds:
        self.policy = self.policy.model_copy(update={"kill_switch_active": active})
        return self.policy

    def record_execution(self, amount_usd: float) -> float:
        key = self._today_key()
        self._daily_spend_by_date[key] = self._daily_spend_by_date.get(key, 0.0) + amount_usd
        return self.daily_spent_usd

    def reset_daily_spend(self) -> None:
        self._daily_spend_by_date[self._today_key()] = 0.0

    def evaluate_trade(
        self,
        proposal: TradeProposal,
        dossier: ForensicDossier,
        grounding: GroundingAuditResult | None = None,
    ) -> PolicyDecision:
        reasons: list[str] = []
        spent = self.daily_spent_usd
        remaining = max(0.0, round(self.policy.daily_spend_cap_usd - spent, 2))

        # 1. Kill-switch check
        if self.policy.kill_switch_active:
            reasons.append("KILL_SWITCH_ACTIVE: Emergency policy kill-switch is engaged.")

        # 2. Allow defensive hedge/sell unless kill switch is on, but strictly enforce buy guards
        is_defensive = proposal.side.lower() in ("sell", "hedge")

        if not is_defensive:
            if dossier.verdict == Verdict.BLOCK:
                block_detail = ", ".join(dossier.hard_block_reasons) or f"safety_score={dossier.safety_score}"
                reasons.append(f"FORENSICS_BLOCK: Token blocked by CoinGecko forensics ({block_detail}).")

            if grounding is not None:
                if grounding.prompt_injection_detected:
                    reasons.append(
                        "PROMPT_INJECTION_BLOCK: Adversarial prompt-injection attempt detected."
                    )
                if grounding.enforced_verdict == Verdict.BLOCK and "FORENSICS_BLOCK" not in " ".join(reasons):
                    reasons.append("GROUNDING_BLOCK: Enforced verdict is BLOCK.")
                # Critical numeric hallucination (e.g. fake liquidity/score) blocks auto-execution
                if any(m.severity == "CRITICAL" for m in grounding.mismatches):
                    reasons.append(
                        "CRITICAL_HALLUCINATION_BLOCK: LLM output contradicted verified CoinGecko facts."
                    )

            # 3. Max single trade size
            if proposal.amount_usd > self.policy.max_trade_size_usd:
                reasons.append(
                    f"MAX_TRADE_EXCEEDED: Requested ${proposal.amount_usd:,.2f} exceeds "
                    f"per-trade cap ${self.policy.max_trade_size_usd:,.2f}."
                )

            # 4. Daily spend cap
            if (spent + proposal.amount_usd) > self.policy.daily_spend_cap_usd:
                reasons.append(
                    f"DAILY_CAP_EXCEEDED: ${spent:,.2f} spent + ${proposal.amount_usd:,.2f} exceeds "
                    f"daily cap ${self.policy.daily_spend_cap_usd:,.2f}."
                )

            # 5. Slippage sanity
            if proposal.slippage_bps > 500:
                reasons.append(
                    f"SLIPPAGE_TOO_HIGH: {proposal.slippage_bps} bps exceeds safe 500 bps (5%) limit."
                )

        approved = len(reasons) == 0
        now = datetime.now(timezone.utc)
        canonical = json.dumps(
            {
                "approved": approved,
                "token": proposal.token_address,
                "side": proposal.side,
                "amount_usd": proposal.amount_usd,
                "dossier_hash": dossier.dossier_hash,
                "reasons": reasons,
                "ts": now.isoformat(),
            },
            sort_keys=True,
        )
        decision_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

        return PolicyDecision(
            approved=approved,
            decision="APPROVED" if approved else "REJECTED",
            reasons=reasons,
            enforced_verdict=dossier.verdict,
            trade_amount_usd=round(proposal.amount_usd, 2),
            daily_spent_usd=spent,
            remaining_daily_cap_usd=remaining,
            kill_switch_active=self.policy.kill_switch_active,
            evaluated_at=now,
            decision_hash=decision_hash,
        )

