"""Tests for Tokenized RWA & Safe-Haven Auto-Hedge Analyzer."""

from app.coingecko.schemas import PoolSnapshot, RWAAssetSnapshot, TokenInfoSnapshot
from app.engine.forensics import ForensicsEngine
from app.engine.rwa_hedge import RWAHedgeAnalyzer


def _sample_rwas() -> list[RWAAssetSnapshot]:
    return [
        RWAAssetSnapshot(
            id="gold",
            symbol="xau",
            name="Gold",
            asset_type="commodity",
            current_price_usd=3640.88,
            market_cap_usd=5_171_111_303,
            volume_24h_usd=285_140_194,
            price_change_24h_pct=0.87,
            high_24h_usd=3674.43,
            low_24h_usd=3609.40,
        ),
        RWAAssetSnapshot(
            id="nvidia",
            symbol="nvda",
            name="Nvidia",
            asset_type="stock",
            current_price_usd=151.80,
            market_cap_usd=414_639_627,
            volume_24h_usd=137_558_258,
            price_change_24h_pct=-1.17,
            high_24h_usd=155.29,
            low_24h_usd=149.53,
        ),
    ]


def test_rwa_analyzer_ranks_gold_top_safe_haven_and_recommends_100pct_hedge_on_critical() -> None:
    analyzer = RWAHedgeAnalyzer()
    benchmarks = analyzer.build_benchmarks(_sample_rwas())
    assert benchmarks[0].id == "gold"
    assert benchmarks[0].stability_score > benchmarks[1].stability_score
    assert benchmarks[0].solana_mint is not None

    engine = ForensicsEngine()
    critical_dossier = engine.evaluate(
        pool=PoolSnapshot(
            pool_address="P1",
            name="RUG / SOL",
            base_token_address="M1",
            reserve_usd=4_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address="M1", symbol="RUG", mint_authority="EvilDev", holder_count=12
        ),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    hedge = analyzer.recommend_hedge(critical_dossier, _sample_rwas())
    assert hedge.should_hedge is True
    assert hedge.suggested_hedge_allocation_pct == 100
    assert hedge.target_rwa_id == "gold"
    assert hedge.target_solana_mint

