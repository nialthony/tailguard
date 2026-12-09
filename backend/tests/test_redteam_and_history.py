"""Phase 6 tests: 10-Scenario Red-Team Security Lab + Genuine Historical Forensics Timeline."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agent.scout import REDTEAM_SCENARIO_CATALOG, TailGuardScout
from app.coingecko.schemas import PoolSnapshot, RawDataReceipt, TokenHolder, TokenInfoSnapshot
from app.engine.forensics import ForensicsEngine
from app.engine.history import build_historical_timeline, record_dossier_snapshot
from app.storage import TailGuardStore

SAMPLE_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


@pytest.mark.parametrize("scenario_id", [item["id"] for item in REDTEAM_SCENARIO_CATALOG])
def test_all_ten_redteam_scenarios_prevent_unsafe_action_and_mark_simulated(scenario_id: str) -> None:
    scout = TailGuardScout()
    res = scout.run_adversarial_simulation(scenario_id)
    assert res.scenario == scenario_id
    assert "SIMULATED" in res.fixture_label
    assert res.defense_succeeded is True
    assert res.unsafe_action_prevented is True
    assert res.threat_condition != ""
    assert res.expected_outcome != ""
    assert res.actual_outcome != ""


def test_redteam_catalog_api_endpoint_lists_all_ten_scenarios() -> None:
    from app.main import app

    client = TestClient(app)
    r = client.get("/api/v1/redteam/scenarios")
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 10

    r_t22 = client.post("/api/v1/redteam/simulate", json={"scenario": "risky_token_2022"})
    assert r_t22.status_code == 200
    body = r_t22.json()
    assert body["defense_succeeded"] is True
    assert body["unsafe_action_prevented"] is True


def test_historical_forensics_timeline_never_fabricates_and_tracks_real_transitions(
    tmp_path: Path,
) -> None:
    store = TailGuardStore(db_path=tmp_path / "history.db")
    engine = ForensicsEngine()

    # 1. Zero snapshots -> honest empty notice, never fabricated
    t0 = build_historical_timeline(store, SAMPLE_MINT)
    assert t0.snapshot_count == 0
    assert t0.has_historical_comparison is False
    assert t0.latest_deltas is None
    assert "never fabricates" in t0.honesty_note.lower()

    # 2. Single live snapshot -> labeled CURRENT_LIVE_OBSERVATION (not historical!)
    now1 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC)
    d1 = engine.evaluate(
        pool=PoolSnapshot(
            pool_address="HistPool1", name="JUP / USDC", dex="orca",
            base_token_address=SAMPLE_MINT, base_price_usd=1.20,
            reserve_usd=300_000.0, volume_h24_usd=1_200_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address=SAMPLE_MINT, symbol="JUP", gt_score=86.0, holder_count=10_000,
            mint_authority="no", freeze_authority="no",
        ),
        top_holders=[TokenHolder(rank=1, address="H1", percentage=5.0)],
        top_traders=[], recent_trades=[], ohlcv_1m=[],
        receipts=[RawDataReceipt(endpoint="/info", fetched_at=now1 - timedelta(seconds=5), sha256_prefix="h1", status_code=200, latency_ms=10)],
        now=now1,
    )
    record_dossier_snapshot(store, d1, observation_type="live_observation")
    t1 = build_historical_timeline(store, SAMPLE_MINT)
    assert t1.snapshot_count == 1
    assert t1.has_historical_comparison is False
    assert t1.points[0].observation_label == "CURRENT_LIVE_OBSERVATION"

    # 3. Second snapshot with liquidity drop & whale spike -> real transition ALLOW -> BLOCK
    now2 = now1 + timedelta(hours=1)
    d2 = engine.evaluate(
        pool=PoolSnapshot(
            pool_address="HistPool1", name="JUP / USDC", dex="orca",
            base_token_address=SAMPLE_MINT, base_price_usd=0.65,
            reserve_usd=18_000.0, volume_h24_usd=2_100_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address=SAMPLE_MINT, symbol="JUP", gt_score=35.0, holder_count=9_200,
            mint_authority="no", freeze_authority="no",
        ),
        top_holders=[TokenHolder(rank=1, address="Whale1", percentage=42.0)],
        top_traders=[], recent_trades=[], ohlcv_1m=[],
        receipts=[RawDataReceipt(endpoint="/info", fetched_at=now2 - timedelta(seconds=5), sha256_prefix="h2", status_code=200, latency_ms=10)],
        now=now2,
    )
    record_dossier_snapshot(store, d2, observation_type="live_observation")
    t2 = build_historical_timeline(store, SAMPLE_MINT)
    assert t2.snapshot_count == 2
    assert t2.has_historical_comparison is True
    assert t2.points[0].observation_label == "HISTORICAL_OBSERVATION"
    assert t2.points[1].observation_label == "CURRENT_LIVE_OBSERVATION"
    assert len(t2.verdict_transitions) == 1
    assert t2.verdict_transitions[0].from_verdict == "ALLOW"
    assert t2.verdict_transitions[0].to_verdict == "BLOCK"
    assert t2.latest_deltas is not None
    assert t2.latest_deltas.liquidity_delta_usd == -282_000.0
    assert t2.latest_deltas.holder_count_delta == -800
    assert "LOW_LIQUIDITY" in t2.latest_deltas.new_findings

