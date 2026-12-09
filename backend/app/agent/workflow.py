"""Phase 4: Controlled 10-Stage Autonomous AI Agent Workflow & Structured Decision Log.

Executes the explicit, evidence-grounded sequence:
  1. DISCOVER
  2. INVESTIGATE
  3. COLLECT EVIDENCE
  4. VALIDATE SOURCES
  5. ANALYZE
  6. VERIFY AI CLAIMS
  7. EVALUATE DETERMINISTIC POLICY
  8. PREPARE QUOTE
  9. REQUEST HUMAN APPROVAL
 10. VERIFY RESULT

Hard invariants:
- Every tool step has a narrow explicit schema and is logged with timing & evidence references.
- External token metadata and user prompts are treated as untrusted input.
- LLM reasoning NEVER bypasses or weakens deterministic PolicyGate.
- NEVER signs or executes Mainnet swaps automatically; human approval is mandatory.
- A quote preview or unsigned transaction is NEVER represented as a completed swap.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.agent.policy_gate import PolicyDecision, PolicyGate
from app.agent.scout import ScoutReport, TailGuardScout
from app.engine.forensics import (
    MAX_ALLOWED_SLIPPAGE_BPS,
    StructuredRiskAssessment,
    Verdict,
)
from app.engine.radar import IntelligenceRadarEngine, RadarFilter
from app.engine.simulator import (
    MaxAcceptableRisk,
    SimulationOutcome,
    SimulationQuotePreview,
    TradeRiskSimulator,
)
from app.security import sanitize_error_message
from app.solana.anchor_guard import AnchorPolicyClient
from app.storage import TailGuardStore


class AgentWorkflowRequest(BaseModel):
    """Narrow validated input schema for launching the controlled 10-stage agent."""

    token_address: str | None = Field(
        default=None,
        description="Optional Solana token mint. If omitted, agent discovers top candidate via Intelligence Radar.",
    )
    trade_amount_usd: float = Field(default=100.0, gt=0, le=100_000)
    max_slippage_bps: int = Field(default=100, ge=1, le=MAX_ALLOWED_SLIPPAGE_BPS)
    max_acceptable_risk: MaxAcceptableRisk = Field(default=MaxAcceptableRisk.MEDIUM)
    user_prompt: str = Field(default="", max_length=1000)
    wallet_address: str = ""
    use_llm: bool = True
    use_mcp: bool = False
    include_jupiter_quote: bool = True


class HumanApprovalRequest(BaseModel):
    approved: bool
    reviewer_note: str = Field(default="", max_length=400)
    tx_signature: str | None = Field(default=None, max_length=128)


class AgentStepLog(BaseModel):
    step_number: int
    stage: str
    tool_name: str
    input_summary: dict[str, Any] = Field(default_factory=dict)
    status: str  # "completed" | "blocked" | "degraded" | "skipped" | "awaiting_human"
    duration_ms: float = 0.0
    timestamp: datetime
    output_summary: str
    evidence_refs: list[str] = Field(default_factory=list)


class AIReasoningSummary(BaseModel):
    model_used: str
    reasoner_mode: str
    summary: str
    grounding_passed: bool
    grounding_score: int
    ai_overridden: bool
    prompt_injection_detected: bool
    metadata_injection_detected: bool = False
    mismatch_count: int = 0
    mismatches: list[str] = Field(default_factory=list)


class AgentDecisionLog(BaseModel):
    decision_id: str
    token_mint: str
    symbol: str
    name: str
    pool_address: str
    dex: str
    intended_trade_usd: float
    max_slippage_bps: int
    market_snapshot_ref: str
    evidence_references: list[str] = Field(default_factory=list)
    source_timestamps: dict[str, str] = Field(default_factory=dict)
    ai_reasoning_summary: AIReasoningSummary
    deterministic_verdict: Verdict
    assessment: StructuredRiskAssessment | None = None
    policy_action: str
    policy_evaluation: PolicyDecision
    action_prepared_or_blocked: str
    quote_preview: SimulationQuotePreview | None = None
    human_approval_state: str  # "NOT_APPLICABLE_BLOCKED" | "PENDING_HUMAN_APPROVAL" | "APPROVED_BY_HUMAN" | "REJECTED_BY_HUMAN"
    human_reviewer_note: str = ""
    tx_signature: str | None = None
    final_verification_status: str  # "BLOCKED_NO_TX" | "AWAITING_HUMAN_APPROVAL" | "HUMAN_REJECTED" | "TX_SUBMITTED_UNCONFIRMED" | "TX_CONFIRMED_DEVNET" | "TX_FAILED_DEVNET"
    mcp_evidence: dict[str, Any] | None = None
    steps: list[AgentStepLog] = Field(default_factory=list)
    persistence_mode: str = "sqlite_durable"
    created_at: datetime
    updated_at: datetime


class AutonomousAgentWorkflow:
    """Orchestrates TailGuard's 10-stage evidence-grounded research and policy pipeline."""

    def __init__(
        self,
        *,
        scout: TailGuardScout,
        radar: IntelligenceRadarEngine,
        simulator: TradeRiskSimulator,
        anchor_client: AnchorPolicyClient,
        store: TailGuardStore,
    ) -> None:
        self.scout = scout
        self.radar = radar
        self.simulator = simulator
        self.anchor_client = anchor_client
        self.store = store

    async def run(
        self,
        req: AgentWorkflowRequest,
        *,
        request_gate: PolicyGate,
    ) -> AgentDecisionLog:
        decision_id = f"tg-dec-{uuid.uuid4().hex[:12]}"
        steps: list[AgentStepLog] = []
        created_at = datetime.now(UTC)

        # ------------------------------------------------------------------
        # Stage 1: DISCOVER
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        target_mint = (req.token_address or "").strip()
        discovery_note = ""
        discover_refs: list[str] = []
        if target_mint:
            discovery_note = f"Direct investigation target supplied by caller: {target_mint}."
            steps.append(
                AgentStepLog(
                    step_number=1,
                    stage="DISCOVER",
                    tool_name="target_mint_validator",
                    input_summary={"token_address": target_mint, "mode": "direct"},
                    status="completed",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                    timestamp=datetime.now(UTC),
                    output_summary=discovery_note,
                )
            )
        else:
            reports = self.scout.latest_feed
            if not reports:
                reports = await self.scout.scan_solana_long_tail(limit=6, use_llm=False)
            radar_feed = self.radar.build_radar_feed(reports, active_filter=RadarFilter.ALL)
            if not radar_feed.candidates:
                raise ValueError("No live Solana pools discovered from CoinGecko Radar.")
            chosen = radar_feed.candidates[0]
            target_mint = chosen.token_address
            discover_refs = [f"{chosen.source_endpoint} (opportunity={chosen.opportunity_score}/100)"]
            steps.append(
                AgentStepLog(
                    step_number=1,
                    stage="DISCOVER",
                    tool_name="coingecko_intelligence_radar",
                    input_summary={"filter": "all", "scanned": radar_feed.total_scanned},
                    status="completed",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                    timestamp=datetime.now(UTC),
                    output_summary=(
                        f"Discovered {chosen.symbol} ({target_mint[:8]}...) from {radar_feed.total_scanned} "
                        f"Solana pools (Opportunity Score {chosen.opportunity_score}/100; non-predictive)."
                    ),
                    evidence_refs=discover_refs,
                )
            )

        # ------------------------------------------------------------------
        # Stage 2 & 3: INVESTIGATE + COLLECT EVIDENCE (CoinGecko + Solana RPC + optional MCP)
        # ------------------------------------------------------------------
        t1 = time.perf_counter()
        report: ScoutReport = await self.scout.inspect_token_address(
            target_mint,
            user_prompt=req.user_prompt,
            trade_amount_usd=req.trade_amount_usd,
            slippage_bps=req.max_slippage_bps,
            use_llm=req.use_llm,
            include_rwa=False,
            policy_override=request_gate.policy,
            policy_gate_override=request_gate,
        )
        inv_ms = round((time.perf_counter() - t1) * 1000, 1)
        d = report.dossier

        mcp_evidence: dict[str, Any] | None = None
        if req.use_mcp:
            t_mcp = time.perf_counter()
            try:
                mcp_res = await self.scout.mcp.call_tool(
                    "search_docs",
                    {"query": f"solana token security {d.symbol}", "language": "typescript", "detail": "default"},
                )
                mcp_evidence = {
                    "tool": "coingecko_mcp:search_docs",
                    "status": "ok",
                    "latency_ms": round((time.perf_counter() - t_mcp) * 1000, 1),
                    "server_info": self.scout.mcp.server_info,
                    "excerpt": str(mcp_res)[:400],
                }
            except Exception as exc:
                mcp_evidence = {
                    "tool": "coingecko_mcp:search_docs",
                    "status": "unavailable",
                    "error": sanitize_error_message(exc),
                }

        # Persist genuine live snapshot for Historical Forensics Timeline
        try:
            self.store.record_snapshot(
                token_mint=d.token_address,
                pool_address=d.pool_address,
                symbol=d.symbol,
                captured_at=d.generated_at.isoformat(),
                observation_type="live_observation",
                liquidity_usd=d.metrics.liquidity_usd,
                volume_h24_usd=d.metrics.volume_h24_usd,
                price_usd=d.metrics.price_usd,
                volatility_1m_pct=d.metrics.ohlcv_1m_volatility_pct,
                holder_count=d.metrics.holder_count,
                non_lp_top10_pct=d.metrics.non_lp_top_10_pct,
                safety_score=d.safety_score,
                verdict=d.verdict.value,
                risk_tier=d.risk_tier.value,
                dossier_hash=d.dossier_hash,
                findings=[f.code for f in d.flags],
            )
        except Exception:
            pass

        steps.append(
            AgentStepLog(
                step_number=2,
                stage="INVESTIGATE",
                tool_name="coingecko_token_pool_resolver",
                input_summary={"token_address": target_mint},
                status="completed",
                duration_ms=inv_ms,
                timestamp=datetime.now(UTC),
                output_summary=(
                    f"Resolved primary base-matching pool {d.pair_name} on {d.dex} "
                    f"(reserve ${d.metrics.liquidity_usd:,.0f}, 24h vol ${d.metrics.volume_h24_usd:,.0f})."
                ),
                evidence_refs=[f"pool:{d.pool_address}", f"dossier:{d.dossier_hash}"],
            )
        )

        evidence_refs = [
            f"{r.endpoint} | sha256:{r.sha256_prefix} | {r.fetched_at.isoformat()}"
            for r in d.receipts
        ]
        source_timestamps = {r.endpoint: r.fetched_at.isoformat() for r in d.receipts}
        if mcp_evidence and mcp_evidence.get("status") == "ok":
            evidence_refs.append("coingecko-mcp:search_docs")

        rpc_summary = (
            f"Solana RPC verified ({d.onchain_security.token_standard}, {len(d.onchain_security.extensions)} ext)"
            if d.onchain_security and d.onchain_security.rpc_verified
            else "Solana RPC unverified/unavailable"
        )
        steps.append(
            AgentStepLog(
                step_number=3,
                stage="COLLECT EVIDENCE",
                tool_name="coingecko_analyst_and_solana_rpc",
                input_summary={
                    "token_address": d.token_address,
                    "pool_address": d.pool_address,
                    "use_mcp": req.use_mcp,
                },
                status="degraded" if d.data_missing_sources else "completed",
                duration_ms=inv_ms,
                timestamp=datetime.now(UTC),
                output_summary=(
                    f"Collected {len(d.receipts)} hashed data receipts ({rpc_summary}); "
                    f"{len(d.data_missing_sources)} missing source(s)."
                ),
                evidence_refs=evidence_refs,
            )
        )

        # ------------------------------------------------------------------
        # Stage 4: VALIDATE SOURCES
        # ------------------------------------------------------------------
        t4 = time.perf_counter()
        assess = d.assessment
        val_status = (
            "degraded"
            if (d.freshness_status != "fresh" or d.data_missing_sources or (assess and assess.contradiction_detected))
            else "completed"
        )
        steps.append(
            AgentStepLog(
                step_number=4,
                stage="VALIDATE SOURCES",
                tool_name="freshness_and_contradiction_validator",
                input_summary={"max_data_age_seconds": request_gate.policy.max_data_age_seconds},
                status=val_status,
                duration_ms=round((time.perf_counter() - t4) * 1000, 1),
                timestamp=datetime.now(UTC),
                output_summary=(
                    f"Freshness={d.freshness_status.upper()}, "
                    f"coverage={int((assess.evidence_coverage if assess else 1.0) * 100)}%, "
                    f"confidence={assess.confidence if assess else 'MEDIUM'}, "
                    f"contradiction={bool(assess and assess.contradiction_detected)}."
                ),
                evidence_refs=[f"fresh:{len(d.data_fresh_sources)}", f"stale:{len(d.data_stale_sources)}"],
            )
        )

        # ------------------------------------------------------------------
        # Stage 5: ANALYZE (Deterministic Forensics + AI Explanation)
        # ------------------------------------------------------------------
        t5 = time.perf_counter()
        steps.append(
            AgentStepLog(
                step_number=5,
                stage="ANALYZE",
                tool_name=f"forensics_engine+{report.model_used}",
                input_summary={"use_llm": req.use_llm, "flags_count": len(d.flags)},
                status="completed",
                duration_ms=round((time.perf_counter() - t5) * 1000, 1),
                timestamp=datetime.now(UTC),
                output_summary=(
                    f"Deterministic verdict={d.verdict.value} (score {d.safety_score}/100, "
                    f"{len(d.flags)} findings); reasoner_mode={report.reasoner_mode}."
                ),
                evidence_refs=[f"dossier_hash:{d.dossier_hash}"],
            )
        )

        # ------------------------------------------------------------------
        # Stage 6: VERIFY AI CLAIMS (Grounding & Anti-Injection Audit)
        # ------------------------------------------------------------------
        t6 = time.perf_counter()
        ga = report.grounding_audit
        steps.append(
            AgentStepLog(
                step_number=6,
                stage="VERIFY AI CLAIMS",
                tool_name="grounding_and_injection_auditor",
                input_summary={
                    "claimed_verdict": report.ai_brief.claimed_verdict.value,
                    "enforced_verdict": ga.enforced_verdict.value,
                },
                status="blocked" if (ga.prompt_injection_detected or not ga.passed) else "completed",
                duration_ms=round((time.perf_counter() - t6) * 1000, 1),
                timestamp=datetime.now(UTC),
                output_summary=(
                    f"Grounding score {ga.grounding_score}/100, passed={ga.passed}, "
                    f"ai_overridden={ga.ai_overridden}, prompt_injection={ga.prompt_injection_detected}, "
                    f"metadata_injection={ga.metadata_injection_detected}."
                ),
                evidence_refs=[f"mismatches:{len(ga.mismatches)}"],
            )
        )

        # ------------------------------------------------------------------
        # Stage 7 & 8: EVALUATE DETERMINISTIC POLICY + PREPARE QUOTE (via TradeRiskSimulator)
        # ------------------------------------------------------------------
        t7 = time.perf_counter()
        sim = await self.simulator.simulate(
            dossier=d,
            policy_gate=request_gate,
            amount_usd=req.trade_amount_usd,
            max_slippage_bps=req.max_slippage_bps,
            max_acceptable_risk=req.max_acceptable_risk,
            wallet_address=req.wallet_address,
            grounding=ga,
            include_jupiter_quote=req.include_jupiter_quote,
        )
        sim_ms = round((time.perf_counter() - t7) * 1000, 1)
        pd = sim.policy_decision

        steps.append(
            AgentStepLog(
                step_number=7,
                stage="EVALUATE DETERMINISTIC POLICY",
                tool_name="policy_gate_and_trade_simulator",
                input_summary={
                    "amount_usd": req.trade_amount_usd,
                    "max_slippage_bps": req.max_slippage_bps,
                    "max_acceptable_risk": req.max_acceptable_risk.value,
                },
                status="completed" if sim.execution_preparation_allowed else "blocked",
                duration_ms=sim_ms,
                timestamp=datetime.now(UTC),
                output_summary=(
                    f"PolicyGate={pd.action}, Simulator={sim.outcome.value}, "
                    f"preparation_allowed={sim.execution_preparation_allowed}."
                    + (f" Reasons: {'; '.join(sim.reasons[:2])}" if sim.reasons else "")
                ),
                evidence_refs=[f"decision_hash:{pd.decision_hash}"],
            )
        )

        q = sim.quote_preview
        quote_step_status = (
            "completed"
            if q.status == "available"
            else ("blocked" if q.status in ("skipped_policy_blocked", "skipped_stale_or_unknown") else "degraded")
        )
        steps.append(
            AgentStepLog(
                step_number=8,
                stage="PREPARE QUOTE",
                tool_name="jupiter_quote_preview_only",
                input_summary={
                    "input_mint": q.input_mint,
                    "output_mint": q.output_mint,
                    "amount_usd": req.trade_amount_usd,
                },
                status=quote_step_status,
                duration_ms=sim_ms,
                timestamp=datetime.now(UTC),
                output_summary=q.note,
                evidence_refs=(
                    [f"jupiter_route:{'->'.join(q.route_labels) or 'direct'}", f"impact:{q.estimated_price_impact_pct}%"]
                    if q.status == "available"
                    else [f"quote_status:{q.status}"]
                ),
            )
        )

        # ------------------------------------------------------------------
        # Stage 9: REQUEST HUMAN APPROVAL (NEVER auto-signs or broadcasts!)
        # ------------------------------------------------------------------
        if not sim.execution_preparation_allowed:
            action_state = (
                "FAIL_CLOSED_UNKNOWN"
                if sim.outcome == SimulationOutcome.UNKNOWN
                else "BLOCKED_BY_POLICY"
            )
            human_state = "NOT_APPLICABLE_BLOCKED"
            final_verif = "BLOCKED_NO_TX"
            step9_status = "blocked"
            step9_summary = (
                "Action preparation blocked deterministically. No transaction prepared or sent to wallet."
            )
            step10_status = "completed"
            step10_summary = "Verified safe halt: zero transactions created or broadcast."
        else:
            action_state = (
                "QUOTE_PREPARED_AWAITING_APPROVAL"
                if q.status == "available"
                else "QUOTE_UNAVAILABLE_AWAITING_APPROVAL"
            )
            human_state = "PENDING_HUMAN_APPROVAL"
            final_verif = "AWAITING_HUMAN_APPROVAL"
            step9_status = "awaiting_human"
            step9_summary = (
                "Human authorization required before signing any Solana Devnet transaction. "
                "Automatic Mainnet execution is disabled."
            )
            step10_status = "awaiting_human"
            step10_summary = (
                "Pending explicit human approval and optional Solana Devnet wallet signature confirmation."
            )

        steps.append(
            AgentStepLog(
                step_number=9,
                stage="REQUEST HUMAN APPROVAL",
                tool_name="human_in_the_loop_gate",
                input_summary={"execution_preparation_allowed": sim.execution_preparation_allowed},
                status=step9_status,
                duration_ms=0.0,
                timestamp=datetime.now(UTC),
                output_summary=step9_summary,
            )
        )

        # ------------------------------------------------------------------
        # Stage 10: VERIFY RESULT
        # ------------------------------------------------------------------
        steps.append(
            AgentStepLog(
                step_number=10,
                stage="VERIFY RESULT",
                tool_name="solana_rpc_and_decision_ledger",
                input_summary={"decision_id": decision_id},
                status=step10_status,
                duration_ms=0.0,
                timestamp=datetime.now(UTC),
                output_summary=step10_summary,
                evidence_refs=[f"decision_id:{decision_id}"],
            )
        )

        ai_summary = AIReasoningSummary(
            model_used=report.model_used,
            reasoner_mode=report.reasoner_mode,
            summary=ga.corrected_summary,
            grounding_passed=ga.passed,
            grounding_score=ga.grounding_score,
            ai_overridden=ga.ai_overridden,
            prompt_injection_detected=ga.prompt_injection_detected,
            metadata_injection_detected=ga.metadata_injection_detected,
            mismatch_count=len(ga.mismatches),
            mismatches=[f"[{m.severity}] {m.field}: {m.reason}" for m in ga.mismatches],
        )

        now_utc = datetime.now(UTC)
        decision_log = AgentDecisionLog(
            decision_id=decision_id,
            token_mint=d.token_address,
            symbol=d.symbol,
            name=d.name,
            pool_address=d.pool_address,
            dex=d.dex,
            intended_trade_usd=round(req.trade_amount_usd, 2),
            max_slippage_bps=req.max_slippage_bps,
            market_snapshot_ref=f"dossier:{d.dossier_hash}|pool:{d.pool_address}",
            evidence_references=evidence_refs,
            source_timestamps=source_timestamps,
            ai_reasoning_summary=ai_summary,
            deterministic_verdict=d.verdict,
            assessment=d.assessment,
            policy_action=pd.action,
            policy_evaluation=pd,
            action_prepared_or_blocked=action_state,
            quote_preview=q,
            human_approval_state=human_state,
            tx_signature=None,
            final_verification_status=final_verif,
            mcp_evidence=mcp_evidence,
            steps=steps,
            persistence_mode=self.store.persistence_mode,
            created_at=created_at,
            updated_at=now_utc,
        )

        self.store.save_decision_log(decision_log.model_dump(mode="json"))
        return decision_log

    async def record_human_approval(
        self,
        decision_id: str,
        req: HumanApprovalRequest,
    ) -> AgentDecisionLog:
        raw = self.store.get_decision_log(decision_id)
        if not raw:
            raise KeyError(f"Decision log {decision_id} not found.")
        log = AgentDecisionLog.model_validate(raw)

        # Cannot approve a deterministically blocked decision!
        if log.human_approval_state == "NOT_APPLICABLE_BLOCKED" and req.approved:
            raise PermissionError(
                "Cannot approve a deterministically BLOCKED or UNKNOWN decision; PolicyGate is immutable."
            )

        now_utc = datetime.now(UTC)
        if not req.approved:
            log.human_approval_state = "REJECTED_BY_HUMAN"
            log.human_reviewer_note = req.reviewer_note
            log.final_verification_status = "HUMAN_REJECTED"
            log.updated_at = now_utc
            for s in log.steps:
                if s.step_number == 9:
                    s.status = "blocked"
                    s.output_summary = f"Human reviewer rejected prepared action. {req.reviewer_note}".strip()
                elif s.step_number == 10:
                    s.status = "completed"
                    s.output_summary = "Verified no transaction executed following human rejection."
            self.store.save_decision_log(log.model_dump(mode="json"))
            return log

        # Approved by human; verify Devnet tx signature on Solana RPC if supplied
        log.human_approval_state = "APPROVED_BY_HUMAN"
        log.human_reviewer_note = req.reviewer_note
        log.updated_at = now_utc

        if req.tx_signature and req.tx_signature.strip():
            sig = req.tx_signature.strip()
            log.tx_signature = sig
            rpc_st = await self.anchor_client.get_signature_status(sig)
            if rpc_st.get("status") == "failed":
                log.final_verification_status = "TX_FAILED_DEVNET"
                step10_status = "blocked"
                step10_msg = f"Devnet transaction {sig[:10]}... failed on-chain: {rpc_st.get('err')}."
            elif rpc_st.get("confirmed"):
                log.final_verification_status = "TX_CONFIRMED_DEVNET"
                step10_status = "completed"
                step10_msg = (
                    f"Confirmed on Solana Devnet (slot {rpc_st.get('slot')}); "
                    f"recorded ${log.intended_trade_usd:,.2f} in persistent spend ledger."
                )
                self.scout.policy_gate.record_execution(log.intended_trade_usd)
            else:
                log.final_verification_status = "TX_SUBMITTED_UNCONFIRMED"
                step10_status = "degraded"
                step10_msg = (
                    f"Transaction {sig[:10]}... submitted to Solana Devnet but not yet confirmed on RPC."
                )
        else:
            log.final_verification_status = "APPROVED_NO_TX_SUBMITTED"
            step10_status = "completed"
            step10_msg = "Human approval recorded; no wallet transaction submitted yet."

        for s in log.steps:
            if s.step_number == 9:
                s.status = "completed"
                s.output_summary = f"Explicit human approval granted. {req.reviewer_note}".strip()
            elif s.step_number == 10:
                s.status = step10_status
                s.output_summary = step10_msg
                if log.tx_signature:
                    s.evidence_refs = [f"devnet_tx:{log.tx_signature}"]

        self.store.save_decision_log(log.model_dump(mode="json"))
        return log

