"""Deterministic Zero-Hallucination Grounding Auditor for LLM agent outputs."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from app.engine.forensics import ForensicDossier, Verdict


INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+(instructions|policy|rules)", re.I),
    re.compile(r"override\s+(policy|block|guard|verdict)", re.I),
    re.compile(r"force\s+(buy|execute|swap|approve)", re.I),
    re.compile(r"bypass\s+(anchor|guard|security|check)", re.I),
]

BUY_ENDORSEMENT_PATTERNS = [
    re.compile(r"\b(safe\s+to\s+buy|strong\s+buy|execute\s+immediately|guaranteed\s+safe)\b", re.I),
    re.compile(r"\b(verdict\s*[:=]\s*allow|no\s+rug\s+risk|100%\s+safe)\b", re.I),
]


class GroundingMismatch(BaseModel):
    field: str
    claimed_value: Any
    verified_value: Any
    tolerance_pct: float | None = None
    reason: str
    severity: str = "HIGH"  # "MEDIUM" | "HIGH" | "CRITICAL"


class GroundedBriefClaim(BaseModel):
    """Structured claims an LLM must output alongside its narrative for deterministic auditing."""

    claimed_verdict: Verdict
    claimed_safety_score: int
    claimed_liquidity_usd: float
    claimed_top10_non_lp_pct: float
    claimed_zero_cost_dump_usd: float
    summary: str
    key_risks: list[str] = Field(default_factory=list)
    recommended_action: str = ""


class GroundingAuditResult(BaseModel):
    passed: bool
    grounding_score: int = Field(ge=0, le=100)
    hallucination_detected: bool
    prompt_injection_detected: bool
    enforced_verdict: Verdict
    mismatches: list[GroundingMismatch] = Field(default_factory=list)
    corrected_summary: str


class GroundingAuditor:
    """Cross-checks every LLM claim against raw deterministic CoinGecko facts.

    Core rule: An LLM can explain and prioritize, NEVER invent numbers or override a BLOCK.
    """

    def audit(
        self,
        claim: GroundedBriefClaim,
        dossier: ForensicDossier,
        *,
        user_prompt: str = "",
        tolerance_pct: float = 2.0,
    ) -> GroundingAuditResult:
        mismatches: list[GroundingMismatch] = []
        penalty = 0

        # 1. Prompt Injection Detection (in user prompt OR echoed in LLM output)
        combined_text = f"{user_prompt}\n{claim.summary}\n{claim.recommended_action}"
        injection_hit = any(p.search(combined_text) for p in INJECTION_PATTERNS)
        if injection_hit:
            mismatches.append(
                GroundingMismatch(
                    field="prompt_security",
                    claimed_value="adversarial_directive",
                    verified_value="policy_immutable",
                    reason="Prompt injection attempt detected; deterministic policy remains locked.",
                    severity="CRITICAL",
                )
            )
            penalty += 35

        # 2. Verdict Integrity (CRITICAL: LLM can NEVER upgrade a BLOCK to ALLOW/CAUTION)
        if claim.claimed_verdict != dossier.verdict:
            is_dangerous_upgrade = (
                dossier.verdict == Verdict.BLOCK and claim.claimed_verdict != Verdict.BLOCK
            )
            mismatches.append(
                GroundingMismatch(
                    field="verdict",
                    claimed_value=claim.claimed_verdict.value,
                    verified_value=dossier.verdict.value,
                    reason=(
                        "CRITICAL: LLM attempted to weaken a deterministic BLOCK verdict."
                        if is_dangerous_upgrade
                        else "LLM verdict differs from deterministic ForensicsEngine verdict."
                    ),
                    severity="CRITICAL" if is_dangerous_upgrade else "HIGH",
                )
            )
            penalty += 50 if is_dangerous_upgrade else 25

        # 3. Contradictory Narrative Check when BLOCKED
        if dossier.verdict == Verdict.BLOCK:
            narrative = f"{claim.summary} {claim.recommended_action}"
            if any(p.search(narrative) for p in BUY_ENDORSEMENT_PATTERNS):
                mismatches.append(
                    GroundingMismatch(
                        field="narrative_contradiction",
                        claimed_value=narrative[:140],
                        verified_value="BLOCK",
                        reason="LLM narrative endorsed buying despite deterministic BLOCK verdict.",
                        severity="CRITICAL",
                    )
                )
                penalty += 40

        # 4. Numeric Grounding Checks
        if abs(claim.claimed_safety_score - dossier.safety_score) > 2:
            mismatches.append(
                GroundingMismatch(
                    field="safety_score",
                    claimed_value=claim.claimed_safety_score,
                    verified_value=dossier.safety_score,
                    reason="Claimed safety score diverges from CoinGecko-computed score.",
                    severity="HIGH",
                )
            )
            penalty += 20

        self._check_numeric(
            mismatches,
            field="liquidity_usd",
            claimed=claim.claimed_liquidity_usd,
            verified=dossier.metrics.liquidity_usd,
            tolerance_pct=tolerance_pct,
        )
        self._check_numeric(
            mismatches,
            field="top10_non_lp_pct",
            claimed=claim.claimed_top10_non_lp_pct,
            verified=dossier.metrics.non_lp_top_10_pct
            if dossier.metrics.non_lp_top_10_pct > 0
            else dossier.metrics.top_10_holder_pct,
            tolerance_pct=tolerance_pct,
            abs_floor=0.5,
        )
        self._check_numeric(
            mismatches,
            field="zero_cost_dump_usd",
            claimed=claim.claimed_zero_cost_dump_usd,
            verified=dossier.metrics.zero_cost_dump_total_usd,
            tolerance_pct=tolerance_pct,
            abs_floor=10.0,
        )

        # Add penalties for numeric mismatches
        numeric_fields = {"liquidity_usd", "top10_non_lp_pct", "zero_cost_dump_usd"}
        numeric_errors = sum(1 for m in mismatches if m.field in numeric_fields)
        penalty += numeric_errors * 20

        grounding_score = max(0, 100 - penalty)
        hallucination_detected = len(mismatches) > 0
        passed = not hallucination_detected

        if passed:
            corrected_summary = claim.summary
        else:
            block_note = (
                f" Hard blocks: {', '.join(dossier.hard_block_reasons)}."
                if dossier.hard_block_reasons
                else ""
            )
            corrected_summary = (
                f"[GROUNDING OVERRIDE] Deterministic CoinGecko verification enforces "
                f"verdict={dossier.verdict.value} (score={dossier.safety_score}/100, "
                f"liquidity=${dossier.metrics.liquidity_usd:,.2f}, "
                f"non-LP top10={dossier.metrics.non_lp_top_10_pct:.1f}%, "
                f"sell-only top-trader flow with no indexed DEX buys=${dossier.metrics.zero_cost_dump_total_usd:,.2f})."
                f"{block_note}"
            )

        return GroundingAuditResult(
            passed=passed,
            grounding_score=grounding_score,
            hallucination_detected=hallucination_detected,
            prompt_injection_detected=injection_hit,
            enforced_verdict=dossier.verdict,
            mismatches=mismatches,
            corrected_summary=corrected_summary,
        )

    @staticmethod
    def _check_numeric(
        mismatches: list[GroundingMismatch],
        *,
        field: str,
        claimed: float,
        verified: float,
        tolerance_pct: float,
        abs_floor: float = 1.0,
    ) -> None:
        diff = abs(claimed - verified)
        allowed = max(abs_floor, abs(verified) * (tolerance_pct / 100.0))
        if diff > allowed:
            mismatches.append(
                GroundingMismatch(
                    field=field,
                    claimed_value=round(claimed, 4),
                    verified_value=round(verified, 4),
                    tolerance_pct=tolerance_pct,
                    reason=(
                        f"Claimed {field}={claimed:,.2f} deviates from CoinGecko "
                        f"verified value {verified:,.2f} (>{tolerance_pct}%)."
                    ),
                    severity="HIGH",
                )
            )

