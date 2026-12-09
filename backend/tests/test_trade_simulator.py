"""Phase 3 tests: What-If Trade Risk Simulator (position sizing, real quote preview, fail-closed)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.agent.policy_gate import PolicyGate
from app.coingecko.schemas import (
    OHLCVCandle,
    PoolSnapshot,
    RawDataReceipt,
    TokenHolder,
    TokenInfoSnapshot,
)
from app.engine.forensics import ForensicsEngine, PolicyThresholds
from app.engine.simulator import MaxAcceptableRisk, SimulationOutcome, TradeRiskSimulator
from app.solana.jupiter import JupiterQuote, JupiterRouter

SAMPLE_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def _make_dossier(
    *,
    reserve_usd: float = 300_000.0,
    mint_authority: str | None = "no",
    missing_sources: list[str] | None = None,
    receipt_age_seconds: int = 10,
):
    now = datetime.now(UTC)
    pool = PoolSnapshot(
        pool_address="SimPool11111111111111111111111111111111111",
        name="JUP / USDC",
        dex="orca",
        base_token_address=SAMPLE_MINT,
        base_price_usd=1.0,
        fdv_usd=1_000_000_000.0,
        reserve_usd=reserve_usd,
        volume_h24_usd=1_500_000.0,
        buys_h1=150,
        sells_h1=120,
    )
    info = TokenInfoSnapshot(
        address=SAMPLE_MINT,
        name="Jupiter",
        symbol="JUP",
        decimals=6,
        gt_score=88.0,
        holder_count=20_000,
        top_10_holder_pct=18.0,
        mint_authority=mint_authority,
        freeze_authority="no",
        is_honeypot="false",
    )
    holders = [
        TokenHolder(rank=1, address="LP1", label="LP", percentage=35.0),
        TokenHolder(rank=2, address="H1", label=None, percentage=5.0),
        TokenHolder(rank=3, address="H2", label=None, percentage=4.0),
    ]
    rcpt = RawDataReceipt(
        endpoint="/onchain/networks/solana/tokens/JUP/info",
        fetched_at=now - timedelta(seconds=receipt_age_seconds),
        sha256_prefix="simrcpt123",
        status_code=200,
        latency_ms=15.0,
    )
    return ForensicsEngine().evaluate(
        pool=pool,
        token_info=info,
        top_holders=holders,
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[
            OHLCVCandle(timestamp=1, open=0.99, high=1.01, low=0.98, close=1.0, volume=1000),
            OHLCVCandle(timestamp=2, open=1.0, high=1.02, low=0.99, close=1.01, volume=1100),
        ],
        receipts=[rcpt],
        missing_sources=missing_sources,
        now=now,
    )


@pytest.mark.asyncio
async def test_simulator_clean_trade_with_real_quote_allows_preparation_without_executing() -> None:
    router = JupiterRouter()

    async def _fake_quote(*, input_mint: str, output_mint: str, amount_atomic: int, slippage_bps: int = 100):
        return JupiterQuote(
            input_mint=input_mint,
            output_mint=output_mint,
            in_amount=str(amount_atomic),
            out_amount="99500000",
            price_impact_pct=0.18,
            slippage_bps=slippage_bps,
            quoted_at=datetime.now(UTC),
            route_labels=["Orca Whirlpool"],
            raw_quote={"routePlan": [{"swapInfo": {"label": "Orca Whirlpool"}}]},
        )

    router.get_quote = _fake_quote  # type: ignore[method-assign]
    sim = TradeRiskSimulator(jupiter=router)
    dossier = _make_dossier(reserve_usd=400_000.0)

    res = await sim.simulate(
        dossier=dossier,
        policy_gate=PolicyGate(),
        amount_usd=100.0,
        max_slippage_bps=100,
        max_acceptable_risk=MaxAcceptableRisk.MEDIUM,
    )
    assert res.outcome == SimulationOutcome.ALLOW
    assert res.execution_preparation_allowed is True
    assert res.swap_executed is False
    assert res.position_liquidity.adequacy == "ADEQUATE"
    assert res.position_liquidity.position_to_liquidity_pct == 0.025
    assert res.quote_preview.status == "available"
    assert res.quote_preview.estimated_price_impact_pct == 0.18
    assert res.quote_preview.out_amount_ui == 99.5
    assert res.slippage_status == "PASS"
    assert "never treated as a Jupiter execution quote" in res.spot_reference_note


@pytest.mark.asyncio
async def test_simulator_blocks_risky_token_and_never_calls_jupiter_or_fabricates_impact() -> None:
    router = JupiterRouter()

    async def _should_not_call(**_kw):
        raise AssertionError("Jupiter /quote must NOT be called for a blocked token!")

    router.get_quote = _should_not_call  # type: ignore[method-assign]
    sim = TradeRiskSimulator(jupiter=router)
    blocked_dossier = _make_dossier(reserve_usd=250_000.0, mint_authority="EvilDevMint11111111111111111")

    res = await sim.simulate(
        dossier=blocked_dossier,
        policy_gate=PolicyGate(),
        amount_usd=100.0,
        max_slippage_bps=100,
    )
    assert res.outcome == SimulationOutcome.BLOCK
    assert res.execution_preparation_allowed is False
    assert res.swap_executed is False
    assert res.quote_preview.status == "skipped_policy_blocked"
    assert res.quote_preview.estimated_price_impact_pct is None


@pytest.mark.asyncio
async def test_simulator_returns_unknown_and_fails_closed_on_stale_or_missing_data() -> None:
    router = JupiterRouter()

    async def _should_not_call(**_kw):
        raise AssertionError("Jupiter /quote must NOT be called when mandatory data is stale!")

    router.get_quote = _should_not_call  # type: ignore[method-assign]
    sim = TradeRiskSimulator(jupiter=router)
    stale_dossier = _make_dossier(reserve_usd=300_000.0, receipt_age_seconds=500)

    res = await sim.simulate(
        dossier=stale_dossier,
        policy_gate=PolicyGate(),
        amount_usd=100.0,
        max_slippage_bps=100,
    )
    assert res.outcome == SimulationOutcome.UNKNOWN
    assert res.execution_preparation_allowed is False
    assert res.data_freshness == "STALE"
    assert res.quote_preview.status == "skipped_stale_or_unknown"
    assert res.quote_preview.estimated_price_impact_pct is None


@pytest.mark.asyncio
async def test_simulator_warns_when_quote_unavailable_and_blocks_impact_exceeding_slippage() -> None:
    router = JupiterRouter()

    async def _boom(**_kw):
        raise RuntimeError("Jupiter 503 unavailable")

    router.get_quote = _boom  # type: ignore[method-assign]
    sim = TradeRiskSimulator(jupiter=router)
    clean_dossier = _make_dossier(reserve_usd=300_000.0)

    res_unavail = await sim.simulate(
        dossier=clean_dossier,
        policy_gate=PolicyGate(),
        amount_usd=100.0,
        max_slippage_bps=100,
    )
    assert res_unavail.outcome == SimulationOutcome.WARN
    assert res_unavail.quote_preview.status == "unavailable"
    assert res_unavail.quote_preview.estimated_price_impact_pct is None

    # High price impact exceeding slippage tolerance -> BLOCK
    async def _high_impact(*, input_mint: str, output_mint: str, amount_atomic: int, slippage_bps: int = 100):
        return JupiterQuote(
            input_mint=input_mint,
            output_mint=output_mint,
            in_amount=str(amount_atomic),
            out_amount="90000000",
            price_impact_pct=3.5,
            slippage_bps=slippage_bps,
            quoted_at=datetime.now(UTC),
            route_labels=["Raydium"],
            raw_quote={},
        )

    router.get_quote = _high_impact  # type: ignore[method-assign]
    res_impact = await sim.simulate(
        dossier=clean_dossier,
        policy_gate=PolicyGate(),
        amount_usd=100.0,
        max_slippage_bps=100,  # 1.0% < 3.5% impact
    )
    assert res_impact.outcome == SimulationOutcome.BLOCK
    assert res_impact.execution_preparation_allowed is False
    assert res_impact.slippage_status == "FAIL_IMPACT_EXCEEDS_SLIPPAGE"
    assert any("PRICE_IMPACT_EXCEEDS_SLIPPAGE" in r for r in res_impact.reasons)


@pytest.mark.asyncio
async def test_simulator_enforces_position_to_liquidity_cap_and_risk_tolerance() -> None:
    sim = TradeRiskSimulator()
    # $60k pool with $7,000 order (11.67% of pool -> hard block even if trade cap raised)
    dossier = _make_dossier(reserve_usd=60_000.0)
    gate = PolicyGate(PolicyThresholds(max_trade_size_usd=10_000.0, daily_spend_cap_usd=20_000.0))

    res = await sim.simulate(
        dossier=dossier,
        policy_gate=gate,
        amount_usd=7_000.0,
        max_slippage_bps=200,
        include_jupiter_quote=False,
    )
    assert res.outcome == SimulationOutcome.BLOCK
    assert res.position_liquidity.adequacy == "INSUFFICIENT"
    assert res.position_liquidity.position_to_liquidity_pct == pytest.approx(11.667, abs=0.01)
    assert any("POSITION_TOO_LARGE_FOR_POOL" in r for r in res.reasons)


def test_simulate_trade_endpoint_validates_inputs() -> None:
    from app.main import app

    client = TestClient(app)

    # Slippage > 500 bps rejected HTTP 422
    r_slip = client.post(
        "/api/v1/simulate/trade",
        json={"token_address": SAMPLE_MINT, "amount_usd": 100.0, "max_slippage_bps": 600},
    )
    assert r_slip.status_code == 422

    # min_liquidity_usd below $5,000 safety floor rejected HTTP 422
    r_liq = client.post(
        "/api/v1/simulate/trade",
        json={"token_address": SAMPLE_MINT, "amount_usd": 100.0, "min_liquidity_usd": 100.0},
    )
    assert r_liq.status_code == 422

    # Invalid Solana pubkey rejected HTTP 400
    r_mint = client.post(
        "/api/v1/simulate/trade",
        json={"token_address": "../../../../etc/passwdaaaaaaaaaaaaa", "amount_usd": 100.0},
    )
    assert r_mint.status_code == 400

    # Unsupported quote currency rejected HTTP 400
    r_curr = client.post(
        "/api/v1/simulate/trade",
        json={"token_address": SAMPLE_MINT, "amount_usd": 100.0, "quote_currency": "BTC"},
    )
    assert r_curr.status_code == 400

