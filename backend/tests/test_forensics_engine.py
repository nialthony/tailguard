"""Deterministic security & forensics tests for TailGuard ForensicsEngine."""

from datetime import UTC, datetime, timedelta, timezone

from app.coingecko.schemas import (
    OHLCVCandle,
    PoolSnapshot,
    RawDataReceipt,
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


def test_missing_coingecko_security_and_forensics_sources_never_pass_silently() -> None:
    engine = ForensicsEngine()

    # Missing token_info MUST hard-block and mark authorities unknown (not revoked)
    d_sec = engine.evaluate(
        pool=_clean_pool(),
        token_info=TokenInfoSnapshot(address="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        missing_sources=["token_info"],
    )
    assert d_sec.verdict == Verdict.BLOCK
    assert "DATA_UNAVAILABLE_SECURITY" in d_sec.hard_block_reasons
    assert d_sec.mint_authority_status == "unknown"
    assert d_sec.freeze_authority_status == "unknown"

    # Missing top_holders alone downgrades to at least CAUTION (not silently ALLOW)
    d_partial = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        missing_sources=["top_holders"],
    )
    assert d_partial.verdict == Verdict.CAUTION
    assert any(f.code == "DATA_UNAVAILABLE_FORENSICS" for f in d_partial.flags)

    # Missing BOTH top_holders and top_traders hard-blocks
    d_both = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        missing_sources=["top_holders", "top_traders"],
    )
    assert d_both.verdict == Verdict.BLOCK
    assert "DATA_UNAVAILABLE_FORENSICS" in d_both.hard_block_reasons


def test_stale_coingecko_receipts_downgrade_or_block_verdict() -> None:
    engine = ForensicsEngine()
    now = datetime(2026, 12, 5, 12, 0, 0, tzinfo=UTC)

    # 8 minutes old (> 5m policy limit) -> CAUTION + STALE_MARKET_DATA flag
    stale_rcpt = RawDataReceipt(
        endpoint="/onchain/networks/solana/tokens/JUP/info",
        fetched_at=now - timedelta(seconds=480),
        sha256_prefix="abc12345",
        status_code=200,
        latency_ms=42,
    )
    d_stale = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[stale_rcpt],
        now=now,
    )
    assert d_stale.verdict == Verdict.CAUTION
    assert any(f.code == "STALE_MARKET_DATA" for f in d_stale.flags)
    assert d_stale.data_freshness_seconds == 480.0

    # 20 minutes old (> 3x policy limit) -> HARD BLOCK
    very_stale = stale_rcpt.model_copy(update={"fetched_at": now - timedelta(seconds=1200)})
    d_very_stale = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[very_stale],
        now=now,
    )
    assert d_very_stale.verdict == Verdict.BLOCK
    assert "STALE_MARKET_DATA" in d_very_stale.hard_block_reasons


def test_zero_and_non_finite_liquidity_and_unknown_authority_handled_safely() -> None:
    engine = ForensicsEngine()

    # Zero liquidity -> hard block
    d_zero = engine.evaluate(
        pool=_clean_pool().model_copy(update={"reserve_usd": 0.0}),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert d_zero.verdict == Verdict.BLOCK
    assert "LOW_LIQUIDITY" in d_zero.hard_block_reasons

    # Non-finite NaN liquidity -> hard block without crashing
    d_nan = engine.evaluate(
        pool=_clean_pool().model_copy(update={"reserve_usd": float("nan")}),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert d_nan.verdict == Verdict.BLOCK
    assert "INVALID_LIQUIDITY_DATA" in d_nan.hard_block_reasons

    # Explicit 'unknown' authority string -> CAUTION + AUTHORITY_STATUS_UNKNOWN
    d_unk = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info().model_copy(
            update={"mint_authority": "unknown", "freeze_authority": "no"}
        ),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert d_unk.verdict == Verdict.CAUTION
    assert d_unk.mint_authority_status == "unknown"
    assert d_unk.freeze_authority_status == "revoked"
    assert any(f.code == "AUTHORITY_STATUS_UNKNOWN" for f in d_unk.flags)


def test_high_cap_cex_custody_not_hard_blocked_while_long_tail_whale_still_blocked() -> None:
    engine = ForensicsEngine()

    # High-cap established token ($1B FDV, $1.3M liq, 100k holders, revoked authorities)
    # with 55% top-10 (CEX/DAO custody) -> ALLOW with informational note, NOT blocked
    high_cap_holders = [
        TokenHolder(rank=1, address="DaoVault", label=None, percentage=30.0),
        TokenHolder(rank=2, address="BinanceHot", label=None, percentage=25.0),
    ]
    d_high = engine.evaluate(
        pool=_clean_pool().model_copy(update={"fdv_usd": 1_000_000_000.0, "reserve_usd": 1_300_000.0}),
        token_info=_clean_info().model_copy(
            update={"holder_count": 100_000, "gt_score": 85.0, "mint_authority": "no", "freeze_authority": "no"}
        ),
        top_holders=high_cap_holders,
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert d_high.verdict == Verdict.ALLOW
    assert d_high.hard_block_reasons == []
    assert any(f.code == "HIGH_CAP_CUSTODY_CONCENTRATION" for f in d_high.flags)

    # Low-cap long-tail token ($2M FDV, $80k liq, 400 holders) with SAME 55% top-10 -> HARD BLOCK
    d_tail = engine.evaluate(
        pool=_clean_pool().model_copy(update={"fdv_usd": 2_000_000.0, "reserve_usd": 80_000.0}),
        token_info=_clean_info().model_copy(
            update={"holder_count": 400, "gt_score": 45.0, "mint_authority": "no", "freeze_authority": "no"}
        ),
        top_holders=high_cap_holders,
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert d_tail.verdict == Verdict.BLOCK
    assert "WHALE_CONCENTRATION" in d_tail.hard_block_reasons
    assert "SINGLE_WHALE_DOMINANCE" in d_tail.hard_block_reasons


def test_wrapped_sol_ephemeral_holder_count_does_not_false_block() -> None:
    engine = ForensicsEngine()
    wsol_mint = "So11111111111111111111111111111111111111112"
    d_sol = engine.evaluate(
        pool=_clean_pool().model_copy(
            update={
                "base_token_address": wsol_mint,
                "name": "SOL / USDC",
                "reserve_usd": 1_800_000_000.0,
                "fdv_usd": 80_000_000_000.0,
            }
        ),
        token_info=_clean_info().model_copy(
            update={
                "address": wsol_mint,
                "symbol": "SOL",
                "holder_count": 10,
                "gt_score": 89.6,
                "mint_authority": "no",
                "freeze_authority": "no",
            }
        ),
        top_holders=[TokenHolder(rank=1, address="LP1", label="LP", percentage=30.0)],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert d_sol.verdict == Verdict.ALLOW
    assert "THIN_HOLDER_BASE" not in d_sol.hard_block_reasons


def test_timestamp_timezone_clock_skew_and_missing_receipts_freshness() -> None:
    engine = ForensicsEngine()
    eval_now = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)

    # 1. Explicit empty receipts -> freshness_status == 'unknown' (not silently fresh)
    d_unknown = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[],
        now=eval_now,
    )
    assert d_unknown.freshness_status == "unknown"
    assert d_unknown.data_freshness_seconds is None
    assert d_unknown.verdict == Verdict.CAUTION
    assert any(f.code == "DATA_FRESHNESS_UNKNOWN" for f in d_unknown.flags)

    # 2. Severe future receipt timestamp (>30s clock skew) -> freshness_status == 'unknown' (not silently fresh)
    future_rcpt = RawDataReceipt(
        endpoint="/onchain/test",
        fetched_at=eval_now + timedelta(seconds=90),
        sha256_prefix="skew1234",
        status_code=200,
        latency_ms=15,
    )
    d_skew = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[future_rcpt],
        now=eval_now,
    )
    assert d_skew.data_freshness_seconds is None
    assert d_skew.clock_skew_detected is True
    assert d_skew.freshness_status == "unknown"
    assert d_skew.verdict != Verdict.ALLOW
    assert any(f.code == "DATA_FRESHNESS_UNKNOWN" for f in d_skew.flags)

    # 2b. Mixed fresh + stale receipts -> freshness_status == 'stale' and NEVER ALLOW
    mixed_fresh = RawDataReceipt(
        endpoint="/onchain/fresh",
        fetched_at=eval_now - timedelta(seconds=15),
        sha256_prefix="fresh123",
        status_code=200,
        latency_ms=10,
    )
    mixed_stale = RawDataReceipt(
        endpoint="/onchain/stale",
        fetched_at=eval_now - timedelta(seconds=420),
        sha256_prefix="stale123",
        status_code=200,
        latency_ms=10,
    )
    d_mixed = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[mixed_fresh, mixed_stale],
        now=eval_now,
    )
    assert d_mixed.freshness_status == "stale"
    assert d_mixed.data_fresh_sources == ["/onchain/fresh"]
    assert d_mixed.data_stale_sources == ["/onchain/stale"]
    assert d_mixed.verdict != Verdict.ALLOW

    # 3. Non-UTC offset timezone receipt (UTC+7 matching 20s before eval_now) -> normalized accurately
    tz_plus_7 = timezone(timedelta(hours=7))
    offset_rcpt = RawDataReceipt(
        endpoint="/onchain/test",
        fetched_at=(eval_now - timedelta(seconds=20)).astimezone(tz_plus_7),
        sha256_prefix="tz712345",
        status_code=200,
        latency_ms=12,
    )
    d_tz = engine.evaluate(
        pool=_clean_pool(),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[offset_rcpt],
        now=eval_now,
    )
    assert d_tz.data_freshness_seconds == 20.0
    assert d_tz.freshness_status == "fresh"
    assert d_tz.data_oldest_fetched_at == eval_now - timedelta(seconds=20)


def test_sell_only_dump_finding_includes_scope_and_handles_zero_liquidity_denominator() -> None:
    engine = ForensicsEngine()
    traders = [
        TopTraderSnapshot(
            address="SellOnlyWallet1",
            realized_pnl_usd=40_000.0,
            total_buy_count=0,
            total_sell_count=20,
            total_buy_usd=0.0,
            total_sell_usd=40_000.0,
        )
    ]
    d_zero_liq = engine.evaluate(
        pool=_clean_pool().model_copy(update={"reserve_usd": 0.0}),
        token_info=_clean_info(),
        top_holders=_clean_holders(),
        top_traders=traders,
        recent_trades=[],
        ohlcv_1m=[],
    )
    dump_flag = next(f for f in d_zero_liq.flags if f.code == "ZERO_COST_INSIDER_DUMP")
    assert dump_flag.scope_note is not None
    assert "CoinGecko /top_traders" in dump_flag.scope_note
    assert "cannot be computed" in dump_flag.detail
    assert "100.0%" not in dump_flag.detail


def test_phase2_token_2022_extensions_hard_block_and_provenance() -> None:
    from app.engine.forensics import FindingCategory
    from app.solana.token_inspector import (
        TOKEN_2022_PROGRAM_ID,
        SolanaTokenSecuritySnapshot,
        parse_token_2022_extensions,
    )

    raw_exts = [
        {"extension": "permanentDelegate", "state": {"delegate": "EvilDelegate11111111111111111111111111111"}},
        {"extension": "transferHook", "state": {"programId": "HookProg111111111111111111111111111111111"}},
        {"extension": "transferFeeConfig", "state": {"newerTransferFee": {"transferFeeBasisPoints": 750}}},
        {"extension": "defaultAccountState", "state": {"accountState": "frozen"}},
    ]
    names, risky, fee_bps, delegate, hook, def_state = parse_token_2022_extensions(raw_exts)
    assert len(names) == 4
    assert len(risky) == 4
    assert fee_bps == 750
    assert delegate is not None and hook is not None and def_state == "frozen"

    now = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC)
    rcpt = RawDataReceipt(
        endpoint="/onchain/networks/solana/tokens/JUP/info",
        fetched_at=now - timedelta(seconds=10),
        sha256_prefix="cg123456",
        status_code=200,
        latency_ms=22.0,
    )
    onchain = SolanaTokenSecuritySnapshot(
        mint_address="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        rpc_verified=True,
        token_program_id=TOKEN_2022_PROGRAM_ID,
        token_standard="token-2022",
        is_token_2022=True,
        mint_authority=None,
        freeze_authority=None,
        mint_authority_status="revoked",
        freeze_authority_status="revoked",
        extensions=names,
        risky_extensions=risky,
        transfer_fee_bps=fee_bps,
        permanent_delegate=delegate,
        transfer_hook_program=hook,
        default_account_state=def_state,
        fetched_at=now - timedelta(seconds=5),
        evidence_ref="sha256:rpc99887766",
    )

    dossier = ForensicsEngine().evaluate(
        pool=_clean_pool(),
        token_info=_clean_info().model_copy(update={"mint_authority": "no", "freeze_authority": "no"}),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[rcpt],
        onchain_security=onchain,
        now=now,
    )
    assert dossier.verdict == Verdict.BLOCK
    assert "TOKEN_2022_PERMANENT_DELEGATE" in dossier.hard_block_reasons
    assert "TOKEN_2022_DEFAULT_FROZEN" in dossier.hard_block_reasons
    assert "TOKEN_2022_TRANSFER_HOOK" in dossier.hard_block_reasons
    assert dossier.assessment is not None
    assert dossier.assessment.verdict == "BLOCK"
    assert dossier.assessment.severity == RiskTier.CRITICAL
    assert dossier.assessment.confidence == "HIGH"
    assert dossier.assessment.evidence_coverage == 1.0
    assert dossier.assessment.data_freshness == "FRESH"
    assert dossier.assessment.onchain_rpc_verified is True
    assert dossier.assessment.observed_risk_count >= 3

    for flag in dossier.flags:
        assert flag.category in (FindingCategory.OBSERVED_RISK, FindingCategory.WARNING, FindingCategory.UNKNOWN)
        assert flag.data_source
        assert flag.observed_at is not None
        assert flag.evidence_ref is not None


def test_phase2_contradictory_sources_and_unknown_verdict_fail_closed() -> None:
    from app.agent.policy_gate import PolicyGate, TradeProposal
    from app.engine.grounding import GroundedBriefClaim, GroundingAuditor
    from app.solana.token_inspector import SPL_TOKEN_PROGRAM_ID, SolanaTokenSecuritySnapshot

    now = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC)
    rcpt = RawDataReceipt(
        endpoint="/onchain/networks/solana/tokens/JUP/info",
        fetched_at=now - timedelta(seconds=8),
        sha256_prefix="cgabcdef",
        status_code=200,
        latency_ms=15.0,
    )

    # Case 1: Solana RPC sees active mintAuthority while CoinGecko says "no" -> HARD BLOCK
    rpc_active = SolanaTokenSecuritySnapshot(
        mint_address="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        rpc_verified=True,
        token_program_id=SPL_TOKEN_PROGRAM_ID,
        token_standard="spl-token",
        mint_authority="HiddenMintAuth1111111111111111111111111111",
        mint_authority_status="active",
        freeze_authority_status="revoked",
        fetched_at=now - timedelta(seconds=3),
        evidence_ref="sha256:rpcactive1",
    )
    d_rpc_active = ForensicsEngine().evaluate(
        pool=_clean_pool(),
        token_info=_clean_info().model_copy(update={"mint_authority": "no", "freeze_authority": "no"}),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[rcpt],
        onchain_security=rpc_active,
        now=now,
    )
    assert d_rpc_active.verdict == Verdict.BLOCK
    assert "SOURCE_CONTRADICTION_AUTHORITY" in d_rpc_active.hard_block_reasons
    assert "MINT_AUTHORITY_ACTIVE" in d_rpc_active.hard_block_reasons
    assert d_rpc_active.assessment is not None
    assert d_rpc_active.assessment.contradiction_detected is True
    assert d_rpc_active.assessment.verdict == "BLOCK"

    # Case 2: CoinGecko says active while Solana RPC says revoked -> contradiction -> UNKNOWN + fail-closed
    rpc_revoked = SolanaTokenSecuritySnapshot(
        mint_address="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        rpc_verified=True,
        token_program_id=SPL_TOKEN_PROGRAM_ID,
        token_standard="spl-token",
        mint_authority=None,
        mint_authority_status="revoked",
        freeze_authority_status="revoked",
        fetched_at=now - timedelta(seconds=3),
        evidence_ref="sha256:rpcrevoked1",
    )
    d_conflict = ForensicsEngine().evaluate(
        pool=_clean_pool(),
        token_info=_clean_info().model_copy(update={"mint_authority": "SomeDev111", "freeze_authority": "no"}),
        top_holders=_clean_holders(),
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[rcpt],
        onchain_security=rpc_revoked,
        now=now,
    )
    assert d_conflict.verdict == Verdict.UNKNOWN
    assert d_conflict.assessment is not None
    assert d_conflict.assessment.verdict == "UNKNOWN"
    assert d_conflict.assessment.confidence == "LOW"
    assert d_conflict.assessment.contradiction_detected is True

    # PolicyGate MUST fail-closed on UNKNOWN
    decision = PolicyGate().evaluate_trade(
        TradeProposal(token_address=d_conflict.token_address, amount_usd=50.0, side="buy"),
        d_conflict,
    )
    assert decision.approved is False
    assert any("UNKNOWN_RISK_BLOCK" in r for r in decision.reasons)

    # AI claiming ALLOW on an UNKNOWN verdict MUST be overridden
    claim = GroundedBriefClaim(
        claimed_verdict=Verdict.ALLOW,
        claimed_safety_score=d_conflict.safety_score,
        claimed_liquidity_usd=d_conflict.metrics.liquidity_usd,
        claimed_top10_non_lp_pct=d_conflict.metrics.non_lp_top_10_pct,
        claimed_zero_cost_dump_usd=0.0,
        summary="Safe to buy!",
    )
    audit = GroundingAuditor().audit(claim, d_conflict)
    assert audit.passed is False
    assert audit.ai_overridden is True
    assert audit.enforced_verdict == Verdict.UNKNOWN



