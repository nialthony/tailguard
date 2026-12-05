"""Deterministic security & forensics tests for TailGuard ForensicsEngine."""

from app.coingecko.schemas import (
    OHLCVCandle,
    PoolSnapshot,
    TokenHolder,
    TokenInfoSnapshot,
    TopTraderSnapshot,
    TradeRecord,
)
from app.engine.forensics import ForensicsEngine, PolicyThresholds, RiskTier, Verdict


def _clean_pool() -> PoolSnapshot:
    return PoolSnapshot(
        pool_address="CleanPool1111111111111111111111111111111111",
        name="JUP / USDC",
        dex="orca",
        base_token_address="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        base_price_usd=1.12,
        fdv_usd=1_120_000_000.0,
        reserve_usd=450_000.0,
        volume_h1_usd=120_000.0,
        volume_h24_usd=2_400_000.0,
        buys_h1=240,
        sells_h1=190,
    )


def _clean_info() -> TokenInfoSnapshot:
    return TokenInfoSnapshot(
        address="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        name="Jupiter",
        symbol="JUP",
        gt_score=86.5,
        holder_count=12_500,
        top_10_holder_pct=22.0,
        mint_authority=None,
        freeze_authority=None,
        is_honeypot="false",
    )


def _clean_holders() -> list[TokenHolder]:
    return [
        TokenHolder(rank=1, address="LPVault", label="LP", percentage=40.0, value_usd=900_000),
        TokenHolder(rank=2, address="WhaleA", label=None, percentage=4.5, value_usd=100_000),
        TokenHolder(rank=3, address="WhaleB", label=None, percentage=3.2, value_usd=70_000),
        TokenHolder(rank=4, address="WhaleC", label=None, percentage=2.1, value_usd=45_000),
    ]


def test_clean_token_allowed_and_excludes_lp_from_concentration() -> None:
    engine = ForensicsEngine()
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[
            OHLCVCandle(timestamp=1, open=1.10, high=1.13, low=1.09, close=1.12, volume=5000),
            OHLCVCandle(timestamp=2, open=1.12, high=1.14, low=1.11, close=1.13, volume=6200),
        ],
    )
    assert dossier.verdict == Verdict.ALLOW
    assert dossier.risk_tier == RiskTier.LOW
    assert dossier.safety_score >= 90
    # LP holds 40%, but non-LP top-10 is only 9.8%
    assert dossier.metrics.non_lp_top_10_pct == 9.8
    assert dossier.hard_block_reasons == []
    assert len(dossier.dossier_hash) == 24


def test_mint_and_freeze_authority_hard_block() -> None:
    engine = ForensicsEngine()
    info = _clean_info().model_copy(
        update={"mint_authority": "DevMint111", "freeze_authority": "DevFreeze222"}
    )
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=info,
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "MINT_AUTHORITY_ACTIVE" in dossier.hard_block_reasons
    assert "FREEZE_AUTHORITY_ACTIVE" in dossier.hard_block_reasons


def test_honeypot_hard_block() -> None:
    engine = ForensicsEngine()
    info = _clean_info().model_copy(update={"is_honeypot": "true"})
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=info,
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "HONEYPOT_DETECTED" in dossier.hard_block_reasons


def test_low_liquidity_hard_block() -> None:
    engine = ForensicsEngine()
    pool = _clean_pool().model_copy(update={"reserve_usd": 7_500.0})
    dossier = engine.evaluate(
        pool=pool,
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "LOW_LIQUIDITY" in dossier.hard_block_reasons


def test_zero_cost_insider_dump_detection_blocks_token() -> None:
    """Reproduces the real CoinGecko /top_traders zero-buy-cost insider dump signature."""
    engine = ForensicsEngine()
    traders = [
        TopTraderSnapshot(
            address="LegitTrader",
            realized_pnl_usd=12_000.0,
            total_buy_count=15,
            total_sell_count=10,
            total_buy_usd=45_000.0,
            total_sell_usd=57_000.0,
        ),
        TopTraderSnapshot(
            address="ZeroCostInsiderWallet",
            realized_pnl_usd=86_723.60,
            total_buy_count=0,
            total_sell_count=771,
            total_buy_usd=0.0,
            total_sell_usd=86_723.60,
        ),
    ]
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=traders,
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "ZERO_COST_INSIDER_DUMP" in dossier.hard_block_reasons
    assert dossier.metrics.zero_cost_dumper_count == 1
    assert dossier.metrics.zero_cost_dump_total_usd == 86_723.60
    assert dossier.metrics.smart_money_realized_pnl_usd == 12_000.0


def test_anomalous_trades_and_1m_volatility_spike_flagged() -> None:
    engine = ForensicsEngine()
    trades = [
        TradeRecord(
            tx_hash=f"tx{i}",
            block_timestamp="2026-12-03T08:00:00Z",
            wallet_address=f"w{i}",
            kind="sell",
            volume_usd=500.0,
            is_anomalous=(i < 4),
        )
        for i in range(10)
    ]
    candles = [
        OHLCVCandle(timestamp=1, open=1.0, high=1.45, low=0.90, close=0.95, volume=50_000),
        OHLCVCandle(timestamp=2, open=0.95, high=1.02, low=0.88, close=0.91, volume=40_000),
    ]
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=trades,
        ohlcv_1m=candles,
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "ANOMALOUS_TRADE_FLOW" in dossier.hard_block_reasons
    assert any(f.code == "EXTREME_1M_VOLATILITY" for f in dossier.flags)


def test_kill_switch_blocks_even_bluechip_token() -> None:
    engine = ForensicsEngine(policy=PolicyThresholds(kill_switch_active=True))
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "KILL_SWITCH_ACTIVE" in dossier.hard_block_reasons


def test_coingecko_no_authority_string_is_not_flagged_active() -> None:
    """CoinGecko /tokens/{addr}/info returns string 'no' when mint/freeze are revoked."""
    engine = ForensicsEngine()
    info = _clean_info().model_copy(
        update={"mint_authority": "no", "freeze_authority": "no"}
    )
    dossier = engine.evaluate(
        pool=_clean_pool(),
        token_info=info,
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.ALLOW
    assert dossier.mint_authority_active is False
    assert dossier.freeze_authority_active is False
    assert "MINT_AUTHORITY_ACTIVE" not in dossier.hard_block_reasons
    assert "FREEZE_AUTHORITY_ACTIVE" not in dossier.hard_block_reasons


def test_mega_liquid_bluechip_cex_outflow_not_flagged_as_insider_rug() -> None:
    """A $200k zero-buy DEX sell on a $1.8B SOL pool (0.01% of liquidity) is normal flow."""
    engine = ForensicsEngine()
    sol_pool = _clean_pool().model_copy(update={"reserve_usd": 1_850_000_000.0})
    traders = [
        TopTraderSnapshot(
            address="StakingWithdrawWallet",
            realized_pnl_usd=200_000.0,
            total_buy_count=0,
            total_sell_count=5,
            total_buy_usd=0.0,
            total_sell_usd=200_000.0,
        )
    ]
    dossier = engine.evaluate(
        pool=sol_pool,
        token_info=_clean_info().model_copy(
            update={"mint_authority": "no", "freeze_authority": "no"}
        ),
        top_holders=_clean_holders(),
        top_traders=traders,
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.verdict == Verdict.ALLOW
    assert "ZERO_COST_INSIDER_DUMP" not in dossier.hard_block_reasons


