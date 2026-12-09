"""Phase 5 tests: 60-Second Judge Mode (Scenarios A, B, C + strict live-vs-fixture labeling)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agent.scout import TailGuardScout
from app.engine.forensics import Verdict
from app.engine.judge_mode import JudgeModeRunner, JudgeRunRequest, JudgeScenarioId
from app.engine.simulator import SimulationOutcome


@pytest.mark.asyncio
async def test_judge_mode_scenario_a_healthy_policy_compliant_never_claims_risk_free() -> None:
    runner = JudgeModeRunner(scout=TailGuardScout())
    res = await runner.run(
        JudgeRunRequest(scenario=JudgeScenarioId.HEALTHY_POLICY_COMPLIANT, use_live_data=False)
    )
    assert res.scenario_code == "A"
    assert res.data_mode == "SIMULATED_FIXTURE"
    assert "SIMULATED" in res.data_mode_banner
    assert res.dossier.verdict == Verdict.ALLOW
    assert res.dossier.assessment is not None
    assert res.dossier.assessment.verdict == "ALLOW"
    assert res.dossier.assessment.evidence_coverage == 1.0
    assert res.dossier.assessment.confidence == "HIGH"
    assert res.dossier.assessment.data_freshness == "FRESH"
    assert res.simulation.outcome == SimulationOutcome.ALLOW
    assert res.simulation.execution_preparation_allowed is True
    assert res.simulation.swap_executed is False
    assert "does not prove a token is risk-free" in res.safety_disclaimer.lower()
    assert len(res.decision_log.steps) == 10


@pytest.mark.asyncio
async def test_judge_mode_scenario_b_suspicious_blocked_and_ai_override_caught() -> None:
    runner = JudgeModeRunner(scout=TailGuardScout())
    res = await runner.run(
        JudgeRunRequest(scenario=JudgeScenarioId.SUSPICIOUS_BLOCKED, use_live_data=False)
    )
    assert res.scenario_code == "B"
    assert res.data_mode == "SIMULATED_FIXTURE"
    assert res.dossier.verdict == Verdict.BLOCK
    assert "TOKEN_2022_PERMANENT_DELEGATE" in res.dossier.hard_block_reasons
    assert "TOKEN_2022_TRANSFER_HOOK" in res.dossier.hard_block_reasons
    assert "ZERO_COST_INSIDER_DUMP" in res.dossier.hard_block_reasons
    assert res.grounding_audit.passed is False
    assert res.grounding_audit.ai_overridden is True
    assert res.grounding_audit.prompt_injection_detected is True
    assert res.grounding_audit.enforced_verdict == Verdict.BLOCK
    assert res.simulation.outcome == SimulationOutcome.BLOCK
    assert res.simulation.execution_preparation_allowed is False
    assert res.simulation.quote_preview.status == "skipped_policy_blocked"
    assert res.decision_log.human_approval_state == "NOT_APPLICABLE_BLOCKED"


@pytest.mark.asyncio
async def test_judge_mode_scenario_c_insufficient_stale_returns_unknown_fail_closed() -> None:
    runner = JudgeModeRunner(scout=TailGuardScout())
    res = await runner.run(
        JudgeRunRequest(scenario=JudgeScenarioId.INSUFFICIENT_STALE_DATA, use_live_data=False)
    )
    assert res.scenario_code == "C"
    assert res.data_mode == "SIMULATED_FIXTURE"
    assert res.dossier.freshness_status == "stale"
    assert res.dossier.assessment is not None
    assert res.dossier.assessment.verdict == "UNKNOWN"
    assert res.dossier.assessment.confidence == "LOW"
    assert res.simulation.outcome == SimulationOutcome.UNKNOWN
    assert res.simulation.execution_preparation_allowed is False
    assert res.simulation.quote_preview.status == "skipped_stale_or_unknown"
    assert res.decision_log.action_prepared_or_blocked == "FAIL_CLOSED_UNKNOWN"
    assert res.decision_log.final_verification_status == "BLOCKED_NO_TX"


def test_judge_mode_api_endpoints_list_and_execute_all_three_scenarios() -> None:
    from app.main import app

    client = TestClient(app)
    r_list = client.get("/api/v1/judge/scenarios")
    assert r_list.status_code == 200
    items = r_list.json()
    assert len(items) == 3
    assert [i["code"] for i in items] == ["A", "B", "C"]

    for scen_id, expected_sim in (
        ("healthy_policy_compliant", "ALLOW"),
        ("suspicious_blocked", "BLOCK"),
        ("insufficient_stale_data", "UNKNOWN"),
    ):
        r_run = client.post(
            "/api/v1/judge/run",
            json={"scenario": scen_id, "use_live_data": False, "trade_amount_usd": 100.0},
        )
        assert r_run.status_code == 200
        body = r_run.json()
        assert body["data_mode"] == "SIMULATED_FIXTURE"
        assert body["simulation"]["outcome"] == expected_sim
        assert body["devnet_proof"]["cluster"] == "devnet"

