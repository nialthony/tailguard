"""Phase 1 tests: Long-Tail Intelligence Radar Opportunity Score, 7 filters, and honesty rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.agent.policy_gate import PolicyGate, TradeProposal
from app.agent.reasoner import GeminiReasoner
from app.agent.scout import ScoutReport
from app.coingecko.schemas import (
    OHLCVCandle,
    PoolSnapshot,
    RawDataReceipt,
    TokenHolder,
    TokenInfoSnapshot,
    TopTraderSnapshot,
    TradeRecord,
)
from app.engine.forensics import ForensicsEngine, Verdict
from app.engine.grounding import GroundingAuditor
from app.engine.radar import IntelligenceRadarEngine, OpportunityWeights, RadarFilter
from app.engine.rwa_hedge import RWAHedgeAnalyzer


def _make_report(
    *,
    symbol: str,
    token_address: str,
    pool_address: str,
    source_endpoint: str = "/onchain/networks/solana/trending_pools",
    reserve_usd: float = 250_000.0,
    volume_h1_usd: float = 60_000.0,
    volume_h24_usd: float = 600_000.0,
    market_cap_usd: float | None = 12_000_000.0,
    fdv_usd: float = 15_000_000.0,
    pool_created_at: str | None = None,
    holder_count: int = 3_500,
    holders_chart: list[tuple[str, int]] | None = None,
    top_holders: list[TokenHolder] | None = None,
    top_traders: list[TopTraderSnapshot] | None = None,
    recent_trades: list[TradeRecord] | None = None,
    mint_authority: str | None = "no",
    missing_sources: list[str] | None = None,
    receipt_age_seconds: int = 10,
) -> ScoutReport:
    now = datetime.now(UTC)
    pool = PoolSnapshot(
        pool_address=pool_address,
        name=f"{symbol} / USDC",
        dex="orca",
        base_token_address=token_address,
        base_price_usd=0.45,
        fdv_usd=fdv_usd,
        market_cap_usd=market_cap_usd,
        reserve_usd=reserve_usd,
        volume_h1_usd=volume_h1_usd,
        volume_h24_usd=volume_h24_usd,
        buys_h1=140,
        sells_h1=95,
        pool_created_at=pool_created_at,
        source_endpoint=source_endpoint,
    )
    info = TokenInfoSnapshot(
        address=token_address,
        name=f"{symbol} Protocol",
        symbol=symbol,
        gt_score=82.0,
        holder_count=holder_count,
        top_10_holder_pct=20.0,
        mint_authority=mint_authority,
        freeze_authority="no",
        is_honeypot="false",
    )
    holders = (
        top_holders
        if top_holders is not None
        else [
            TokenHolder(rank=1, address="LPVault1", label="LP", percentage=45.0),
            TokenHolder(rank=2, address="Holder1", label=None, percentage=4.2),
            TokenHolder(rank=3, address="Holder2", label=None, percentage=3.1),
        ]
    )
    rcpts = [
        RawDataReceipt(
            endpoint=source_endpoint,
            fetched_at=now - timedelta(seconds=receipt_age_seconds),
            sha256_prefix="radartest1234",
            status_code=200,
            latency_ms=18.0,
        )
    ]
    dossier = ForensicsEngine().evaluate(
        pool=pool,
        token_info=info,
        top_holders=holders,
        top_traders=top_traders or [],
        recent_trades=recent_trades or [],
        ohlcv_1m=[
            OHLCVCandle(timestamp=1, open=0.44, high=0.46, low=0.43, close=0.45, volume=1000),
            OHLCVCandle(timestamp=2, open=0.45, high=0.47, low=0.44, close=0.46, volume=1200),
        ],
        holders_chart=holders_chart,
        receipts=rcpts,
        missing_sources=missing_sources,
        now=now,
    )
    hedge = RWAHedgeAnalyzer().recommend_hedge(dossier, [])
    claim = GeminiReasoner._deterministic_fallback_claim(dossier, hedge)
    audit = GroundingAuditor().audit(claim, dossier)
    decision = PolicyGate().evaluate_trade(
        TradeProposal(token_address=token_address, amount_usd=100.0, side="buy"),
        dossier,
        audit,
    )
    return ScoutReport(
        dossier=dossier,
        hedge=hedge,
        ai_brief=claim,
        grounding_audit=audit,
        policy_preview=decision,
        model_used="deterministic-only",
    )


def test_opportunity_weights_validation_and_custom_weighting() -> None:
    # Weights must sum to 100
    with pytest.raises(ValueError, match="sum to 100"):
        OpportunityWeights(market_activity=50, liquidity_quality=50, holder_dynamics=10)

    clean = _make_report(
        symbol="ALPHA",
        token_address="AlphaMint111111111111111111111111111111111",
        pool_address="AlphaPool111111111111111111111111111111111",
        holders_chart=[("2026-12-01", 3000), ("2026-12-08", 3500)],
    )
    radar = IntelligenceRadarEngine()
    default_cand = radar.score_candidate(clean)
    assert len(default_cand.dimensions) == 6
    assert sum(d.weight_pct for d in default_cand.dimensions) == 100
    assert default_cand.opportunity_score > 65.0
    assert default_cand.risk_verdict == Verdict.ALLOW
    assert "CoinGecko" in default_cand.attribution

    # Custom weights emphasizing data_reliability (100%) produces exact data_reliability score
    custom_w = OpportunityWeights(
        market_activity=0,
        liquidity_quality=0,
        holder_dynamics=0,
        wallet_distribution=0,
        trading_behavior=0,
        data_reliability=100,
    )
    custom_cand = radar.score_candidate(clean, weights=custom_w)
    dr_dim = next(d for d in custom_cand.dimensions if d.dimension == "data_reliability")
    assert custom_cand.opportunity_score == pytest.approx(dr_dim.raw_score, abs=0.2)


def test_high_volume_suspicious_token_never_marked_safe_and_lp_excluded_from_distribution() -> None:
    # Massive 24h volume ($20M) + active mint authority + heavy sell-only top-trader flow
    high_vol_rug = _make_report(
        symbol="PUMPTRAP",
        token_address="TrapMint1111111111111111111111111111111111",
        pool_address="TrapPool1111111111111111111111111111111111",
        reserve_usd=180_000.0,
        volume_h1_usd=2_500_000.0,
        volume_h24_usd=20_000_000.0,
        mint_authority="EvilDevMint1111111111111111111111111111111",
        top_traders=[
            TopTraderSnapshot(
                address="SellOnly1",
                total_buy_count=0,
                total_buy_usd=0.0,
                total_sell_count=50,
                total_sell_usd=65_000.0,
                realized_pnl_usd=65_000.0,
            )
        ],
    )
    cand = IntelligenceRadarEngine().score_candidate(high_vol_rug)
    assert cand.risk_verdict == Verdict.BLOCK
    assert cand.research_priority == "FLAGGED_HIGH_RISK"
    assert RadarFilter.SUSPICIOUS_ACTIVITY.value in cand.matched_filters
    assert RadarFilter.VOLUME_ACCELERATION.value in cand.matched_filters
    # LP holds 45% in _make_report fixture, but non-LP top10 must remain 7.3% (LP excluded)
    assert cand.signals.non_lp_top_10_pct == 7.3


def test_missing_and_stale_data_never_treated_as_positive_signal() -> None:
    sparse = _make_report(
        symbol="SPARSE",
        token_address="SparseMint11111111111111111111111111111111",
        pool_address="SparsePool11111111111111111111111111111111",
        missing_sources=["top_holders", "top_traders", "holders_chart", "recent_trades", "ohlcv_1m"],
        receipt_age_seconds=450,
    )
    cand = IntelligenceRadarEngine().score_candidate(sparse)
    assert RadarFilter.INSUFFICIENT_DATA.value in cand.matched_filters
    assert cand.freshness_status == "stale"
    assert cand.signals.non_lp_top_10_pct is None
    assert cand.signals.sell_only_top_trader_usd is None
    assert cand.signals.anomalous_trade_pct is None
    # Unavailable dimensions MUST score 0 (never positive)
    wd = next(d for d in cand.dimensions if d.dimension == "wallet_distribution")
    tb = next(d for d in cand.dimensions if d.dimension == "trading_behavior")
    assert wd.raw_score == 0.0 and wd.data_available is False
    assert tb.raw_score == 0.0 and tb.data_available is False


def test_all_seven_radar_filters_and_api_endpoint() -> None:
    now = datetime.now(UTC)
    recent_iso = (now - timedelta(hours=6)).isoformat()

    r_growing_new = _make_report(
        symbol="NEWGROW",
        token_address="NewGrowMint1111111111111111111111111111111",
        pool_address="NewGrowPool1111111111111111111111111111111",
        source_endpoint="/onchain/networks/solana/new_pools",
        pool_created_at=recent_iso,
        reserve_usd=140_000.0,
        volume_h1_usd=45_000.0,
        volume_h24_usd=360_000.0,  # 1h=45k vs 15k avg => 3.0x acceleration
        holders_chart=[("2026-12-01", 1000), ("2026-12-08", 1450)],
    )
    r_trending_sus = _make_report(
        symbol="TRENDSUS",
        token_address="TrendSusMint111111111111111111111111111111",
        pool_address="TrendSusPool111111111111111111111111111111",
        source_endpoint="/onchain/networks/solana/trending_pools",
        reserve_usd=40_000.0,
        volume_h1_usd=5_000.0,
        volume_h24_usd=120_000.0,
        mint_authority="Evil111",
    )
    r_insufficient = _make_report(
        symbol="MISSING",
        token_address="MissingMint1111111111111111111111111111111",
        pool_address="MissingPool1111111111111111111111111111111",
        missing_sources=["top_holders", "holders_chart"],
    )

    radar = IntelligenceRadarEngine()
    all_reports = [r_growing_new, r_trending_sus, r_insufficient]
    feed_all = radar.build_radar_feed(all_reports, active_filter=RadarFilter.ALL)

    assert feed_all.total_scanned == 3
    assert feed_all.filter_counts[RadarFilter.NEW_POOLS.value] == 1
    assert feed_all.filter_counts[RadarFilter.TRENDING_POOLS.value] == 2
    assert feed_all.filter_counts[RadarFilter.HIGH_LIQUIDITY.value] == 2
    assert feed_all.filter_counts[RadarFilter.VOLUME_ACCELERATION.value] == 2
    assert feed_all.filter_counts[RadarFilter.SUSPICIOUS_ACTIVITY.value] == 1
    assert feed_all.filter_counts[RadarFilter.HOLDER_GROWTH.value] == 1
    assert feed_all.filter_counts[RadarFilter.INSUFFICIENT_DATA.value] == 1

    # Verify each individual filter slices accurately
    assert [c.symbol for c in radar.build_radar_feed(all_reports, active_filter=RadarFilter.NEW_POOLS).candidates] == ["NEWGROW"]
    assert [c.symbol for c in radar.build_radar_feed(all_reports, active_filter=RadarFilter.SUSPICIOUS_ACTIVITY).candidates] == ["TRENDSUS"]
    assert [c.symbol for c in radar.build_radar_feed(all_reports, active_filter=RadarFilter.HOLDER_GROWTH).candidates] == ["NEWGROW"]
    assert [c.symbol for c in radar.build_radar_feed(all_reports, active_filter=RadarFilter.INSUFFICIENT_DATA).candidates] == ["MISSING"]

    # Verify FastAPI endpoint /api/v1/radar/discover contract & weight validation
    from app.main import app, scout

    orig_feed = scout._latest_feed
    scout._latest_feed = all_reports
    try:
        client = TestClient(app)
        r_ok = client.get("/api/v1/radar/discover?filter=holder_growth&limit=6")
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["applied_filter"] == "holder_growth"
        assert body["returned_count"] == 1
        assert body["candidates"][0]["symbol"] == "NEWGROW"
        assert body["candidates"][0]["pool_age_hours"] is not None
        assert "CoinGecko" in body["attribution"]

        # Invalid weight sum -> HTTP 400
        r_bad_w = client.get("/api/v1/radar/discover?w_market_activity=80")
        assert r_bad_w.status_code == 400

        # Pagination & limit bounds: limit=24 accepted, page=6 rejected (max 5)
        r_limit_ok = client.get("/api/v1/radar/discover?limit=24&page=1")
        assert r_limit_ok.status_code == 200
        r_page_bad = client.get("/api/v1/radar/discover?page=6")
        assert r_page_bad.status_code == 422
    finally:
        scout._latest_feed = orig_feed


async def test_radar_multi_page_accumulation_grows_beyond_single_batch(monkeypatch) -> None:
    """Scanning page 1 then page 2 with accumulate=True merges unique tokens beyond 8-12."""
    from app.agent.scout import TailGuardScout

    scout = TailGuardScout()
    now_rcpt = RawDataReceipt(
        endpoint="/onchain/networks/solana/trending_pools",
        fetched_at=datetime.now(UTC),
        sha256_prefix="pagetest1234",
        status_code=200,
        latency_ms=10.0,
    )

    def _pool(idx: int, endpoint: str) -> PoolSnapshot:
        return PoolSnapshot(
            pool_address=f"PoolPage{idx:02d}" + "1" * 34,
            name=f"TOK{idx} / SOL",
            dex="raydium",
            base_token_address=f"MintPage{idx:02d}" + "1" * 34,
            base_price_usd=0.05,
            fdv_usd=1_000_000.0,
            reserve_usd=200_000.0,
            volume_h1_usd=20_000.0,
            volume_h24_usd=300_000.0,
            source_endpoint=endpoint,
        )

    async def fake_trending(page: int = 1, duration: str = "1h"):
        offset = (page - 1) * 10
        return [_pool(offset + i, "/onchain/networks/solana/trending_pools") for i in range(1, 11)], now_rcpt

    async def fake_new(page: int = 1):
        offset = 100 + (page - 1) * 10
        return [_pool(offset + i, "/onchain/networks/solana/new_pools") for i in range(1, 6)], now_rcpt

    async def fake_inspect_pool(pool: PoolSnapshot, **kwargs):
        return _make_report(
            symbol=pool.name.split(" / ")[0],
            token_address=pool.base_token_address,
            pool_address=pool.pool_address,
            source_endpoint=pool.source_endpoint,
        )

    monkeypatch.setattr(scout.cg, "get_trending_pools", fake_trending)
    monkeypatch.setattr(scout.cg, "get_new_pools", fake_new)
    monkeypatch.setattr(scout, "inspect_pool", fake_inspect_pool)

    batch1 = await scout.scan_solana_long_tail(limit=12, page=1, accumulate=True)
    assert len(batch1) == 12

    batch2 = await scout.scan_solana_long_tail(limit=12, page=2, accumulate=True)
    assert len(batch2) == 24
    assert len({r.dossier.token_address for r in batch2}) == 24


