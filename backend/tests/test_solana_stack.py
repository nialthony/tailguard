"""Tests for TailGuard Solana Stack & Hardened Security Controls."""

from __future__ import annotations

import base64
import json
import time
from datetime import UTC

import pytest
from fastapi.testclient import TestClient
from solders.hash import Hash
from solders.keypair import Keypair
from solders.signature import Signature

from app.agent.policy_gate import PolicyGate
from app.bot.telegram_bot import TailGuardTelegramBot, format_report_telegram
from app.coingecko.schemas import PoolSnapshot, TokenInfoSnapshot
from app.engine.forensics import ForensicsEngine, PolicyThresholds, Verdict
from app.security import sanitize_error_message
from app.solana.anchor_guard import AnchorPolicyClient, anchor_discriminator
from app.solana.jupiter import JupiterRouter
from app.solana.x402 import DEVNET_SOL_LAMPORTS_PRICE, X402Gate

SAMPLE_OWNER = "3TVp4pHfVzU8oapZUkVtmBhd2EVMjCTkeZ7MPkhH9VRB"
SAMPLE_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def test_anchor_pda_derivation_and_discriminator_deterministic() -> None:
    client = AnchorPolicyClient()
    pda1, bump1 = client.derive_policy_pda(SAMPLE_OWNER)
    pda2, bump2 = client.derive_policy_pda(SAMPLE_OWNER)
    assert pda1 == pda2
    assert bump1 == bump2

    r1, _ = client.derive_receipt_pda(pda1, "a86d87ec0181a6625868a9f9")
    r2, _ = client.derive_receipt_pda(pda1, "a86d87ec0181a6625868a9f9")
    assert r1 == r2
    assert len(anchor_discriminator("initialize_policy")) == 8
    assert anchor_discriminator("update_policy") != anchor_discriminator("set_kill_switch")


@pytest.mark.asyncio
async def test_anchor_all_four_instructions_build_cleanly() -> None:
    client = AnchorPolicyClient()

    async def _fake_bh() -> Hash:
        return Hash.default()

    client.get_recent_blockhash = _fake_bh  # type: ignore[method-assign]

    init_tx = await client.build_initialize_policy_tx(SAMPLE_OWNER, PolicyThresholds())
    assert init_tx.instruction == "initialize_policy"
    assert len(base64.b64decode(init_tx.transaction_base64)) > 64

    upd_tx = await client.build_update_policy_tx(SAMPLE_OWNER, PolicyThresholds(max_trade_size_usd=300.0))
    assert upd_tx.instruction == "update_policy"
    assert len(base64.b64decode(upd_tx.transaction_base64)) > 64

    ks_tx = await client.build_set_kill_switch_tx(SAMPLE_OWNER, active=True)
    assert ks_tx.instruction == "set_kill_switch"
    assert len(base64.b64decode(ks_tx.transaction_base64)) > 64

    dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(pool_address="P1", name="RUG/SOL", base_token_address=SAMPLE_MINT, reserve_usd=1000),
        token_info=TokenInfoSnapshot(address=SAMPLE_MINT, symbol="RUG", mint_authority="Evil"),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    audit_tx = await client.build_record_audit_tx(SAMPLE_OWNER, dossier, trade_amount_usd=100.0)
    assert audit_tx.instruction == "log_blocked_audit"
    assert audit_tx.receipt_pda is not None


@pytest.mark.asyncio
async def test_jupiter_router_refuses_blocked_token_before_calling_jupiter() -> None:
    router = JupiterRouter()
    gate = PolicyGate()

    async def _should_not_be_called(**_kwargs):
        raise AssertionError("Jupiter /quote must NEVER be called for a BLOCKED token!")

    router.get_quote = _should_not_be_called  # type: ignore[method-assign]

    rug_dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(pool_address="P1", name="RUG/SOL", base_token_address=SAMPLE_MINT, reserve_usd=2000),
        token_info=TokenInfoSnapshot(address=SAMPLE_MINT, symbol="RUG", is_honeypot="true"),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    res = await router.prepare_guarded_swap(
        policy_gate=gate,
        dossier=rug_dossier,
        amount_usd=50.0,
        side="buy",
    )
    assert res.approved is False
    assert res.execution_status == "blocked"
    assert "BLOCKED" in res.message
    assert res.quote is None


@pytest.mark.asyncio
async def test_jupiter_quote_failure_returns_quote_unavailable_without_fabricating_output() -> None:
    router = JupiterRouter()
    gate = PolicyGate()

    async def _boom(**_kwargs):
        raise RuntimeError("Jupiter upstream 503 CG-secretLeak123456")

    router.get_quote = _boom  # type: ignore[method-assign]

    clean_dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(
            pool_address="P2",
            name="SOL / USDC",
            base_token_address="So11111111111111111111111111111111111111112",
            reserve_usd=500_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address="So11111111111111111111111111111111111111112",
            symbol="SOL",
            gt_score=90.0,
            holder_count=10_000,
            mint_authority="no",
            freeze_authority="no",
        ),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    res = await router.prepare_guarded_swap(
        policy_gate=gate,
        dossier=clean_dossier,
        amount_usd=50.0,
        side="buy",
    )
    assert res.approved is True
    assert res.execution_status == "quote_unavailable"
    assert res.quote is None
    assert "CG-secretLeak" not in res.message
    assert "[REDACTED]" in res.message


@pytest.mark.asyncio
async def test_x402_strict_onchain_verification_rejects_demo_fake_stale_wrong_recipient_and_replays() -> None:
    gate = X402Gate(receiver_wallet=SAMPLE_OWNER, price_usdc=0.01, cluster="devnet")
    challenge = gate.build_challenge("/api/v1/x402/dossier/TEST", "Forensic dossier")
    assert challenge.max_amount_required == "10000"
    assert challenge.devnet_sol_lamports == DEVNET_SOL_LAMPORTS_PRICE

    # 1. Demo bypass string MUST be rejected
    fake_demo = base64.b64encode(json.dumps({"tx_signature": "demo_x402_bypass_123456"}).encode()).decode()
    ok_demo, _, msg_demo = await gate.verify_payment_header(fake_demo)
    assert ok_demo is False
    assert "Invalid" in msg_demo or "Malformed" in msg_demo

    # Generate a real syntactically valid Base58 Solana signature
    kp = Keypair()
    valid_sig = str(kp.sign_message(b"tailguard-x402-settlement"))
    payer_pk = str(kp.pubkey())
    assert Signature.from_string(valid_sig)

    # 2. Stale transaction (>30 min old) MUST be rejected
    async def _stale_rpc(_sig: str):
        return {
            "slot": 100,
            "blockTime": int(time.time()) - 3600,
            "meta": {"err": None, "preBalances": [1_000_000, 0], "postBalances": [900_000, 100_000]},
            "transaction": {"message": {"accountKeys": [{"pubkey": payer_pk}, {"pubkey": SAMPLE_OWNER}]}},
        }

    gate._fetch_transaction = _stale_rpc  # type: ignore[method-assign]
    hdr = base64.b64encode(json.dumps({"tx_signature": valid_sig}).encode()).decode()
    ok_stale, _, msg_stale = await gate.verify_payment_header(hdr)
    assert ok_stale is False
    assert "too old" in msg_stale

    # 3. Wrong recipient MUST be rejected
    async def _wrong_recipient_rpc(_sig: str):
        return {
            "slot": 101,
            "blockTime": int(time.time()) - 10,
            "meta": {"err": None, "preBalances": [1_000_000, 0], "postBalances": [900_000, 100_000]},
            "transaction": {"message": {"accountKeys": [{"pubkey": payer_pk}, {"pubkey": SAMPLE_MINT}]}},
        }

    gate._fetch_transaction = _wrong_recipient_rpc  # type: ignore[method-assign]
    ok_wrong, _, msg_wrong = await gate.verify_payment_header(hdr)
    assert ok_wrong is False
    assert "did not transfer" in msg_wrong

    # 4. Valid fresh Devnet SOL settlement to receiver_wallet succeeds ONCE
    async def _valid_sol_rpc(_sig: str):
        return {
            "slot": 102,
            "blockTime": int(time.time()) - 5,
            "meta": {
                "err": None,
                "preBalances": [1_000_000, 500_000],
                "postBalances": [895_000, 500_000 + DEVNET_SOL_LAMPORTS_PRICE],
            },
            "transaction": {"message": {"accountKeys": [{"pubkey": payer_pk}, {"pubkey": SAMPLE_OWNER}]}},
        }

    gate._fetch_transaction = _valid_sol_rpc  # type: ignore[method-assign]
    ok_good, receipt, _ = await gate.verify_payment_header(hdr)
    assert ok_good is True
    assert receipt is not None
    assert receipt.mode == "onchain_sol_rpc"
    assert receipt.payer == payer_pk

    # 5. Replaying the exact same confirmed signature MUST be rejected
    ok_replay, _, msg_replay = await gate.verify_payment_header(hdr)
    assert ok_replay is False
    assert "Replay rejected" in msg_replay


def test_security_pubkey_path_traversal_policy_floors_and_headers() -> None:
    from app.main import app

    client = TestClient(app)

    # Security headers present on /health
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.headers.get("X-Content-Type-Options") == "nosniff"
    assert r_health.headers.get("X-Frame-Options") == "DENY"
    assert r_health.json()["x402_devnet_onchain_strict"] is True

    # Solana Blinks headers preserved on /actions.json
    r_actions = client.get("/actions.json")
    assert r_actions.status_code == 200
    assert r_actions.headers.get("X-Action-Version") == "2.1.3"

    # Path traversal / SSRF attempts via invalid token_address or wallet MUST fail HTTP 400
    r_ssrf1 = client.post(
        "/api/v1/inspect/token",
        json={"token_address": "../../../../coins/list?x=aaaaaaaaaaa", "trade_amount_usd": 50},
    )
    assert r_ssrf1.status_code == 400

    r_ssrf2 = client.get("/api/v1/wallet/not-a-valid-solana-pubkey/pnl")
    assert r_ssrf2.status_code == 400

    # Weakening PolicyGate below safety floor MUST fail HTTP 400
    r_weak = client.put(
        "/api/v1/policy",
        json=PolicyThresholds(min_liquidity_usd=0.0).model_dump(),
    )
    assert r_weak.status_code == 400

    # Error sanitizer strips accidental API keys
    leaked = sanitize_error_message("HTTP 500 x-cg-pro-api-key=CG-secretKey123456789 AIzaSyAbCdEfGhIjKlMnOpQrStUv")
    assert "CG-secretKey" not in leaked
    assert "AIzaSyAbCdEf" not in leaked
    assert "[REDACTED]" in leaked

    # Calling x402 dossier without X-PAYMENT returns HTTP 402 + header
    r_402 = client.get(f"/api/v1/x402/dossier/{SAMPLE_MINT}")
    assert r_402.status_code == 402
    assert "X-PAYMENT-REQUIRED" in r_402.headers

    # Invalid Solana tx signature status check returns HTTP 400
    r_bad_tx = client.get("/api/v1/solana/tx/not-a-valid-signature")
    assert r_bad_tx.status_code == 400

    # Slippage > 500 bps (5.0%) MUST be rejected across inspect, swap/prepare, policy PUT, and Blinks
    r_slip_inspect = client.post(
        "/api/v1/inspect/token",
        json={"token_address": SAMPLE_MINT, "trade_amount_usd": 50, "slippage_bps": 600},
    )
    assert r_slip_inspect.status_code == 422

    r_slip_swap = client.post(
        "/api/v1/solana/swap/prepare",
        json={"token_address": SAMPLE_MINT, "amount_usd": 50, "slippage_bps": 600, "side": "buy"},
    )
    assert r_slip_swap.status_code == 422

    r_slip_blink = client.post(
        f"/api/actions/tailguard/{SAMPLE_MINT}?mode=buy&amount_usd=25&slippage_bps=600",
        json={"account": SAMPLE_OWNER},
    )
    assert r_slip_blink.status_code == 422

    r_slip_policy = client.put(
        "/api/v1/policy",
        json={**PolicyThresholds().model_dump(), "max_slippage_bps": 800},
    )
    assert r_slip_policy.status_code in (400, 422)

    # Zero or negative amount MUST be rejected
    r_bad_amt = client.post(
        "/api/v1/solana/swap/prepare",
        json={"token_address": SAMPLE_MINT, "amount_usd": -10, "slippage_bps": 100, "side": "buy"},
    )
    assert r_bad_amt.status_code == 422

    # /health exposes single-source-of-truth slippage and data age limits
    assert r_health.json()["max_slippage_bps"] == 500
    assert r_health.json()["max_data_age_seconds"] == 300


@pytest.mark.asyncio
async def test_telegram_bot_help_and_killswitch_commands() -> None:
    from app.agent.scout import TailGuardScout

    scout = TailGuardScout()
    bot = TailGuardTelegramBot(scout)
    assert "TailGuard" in await bot.handle_command("/help")
    assert "ENGAGED" in await bot.handle_command("/killswitch on")
    assert scout.policy_gate.policy.kill_switch_active is True
    assert "released" in await bot.handle_command("/killswitch off")
    assert scout.policy_gate.policy.kill_switch_active is False

    sim = scout.run_adversarial_simulation("zero_cost_insider_trap")
    assert sim.policy_decision.enforced_verdict == Verdict.BLOCK
    assert format_report_telegram is not None


@pytest.mark.asyncio
async def test_inspect_token_address_prefers_base_pool_over_spoofed_quote_scam_pool() -> None:
    from datetime import datetime

    from app.agent.scout import TailGuardScout
    from app.coingecko.schemas import RawDataReceipt

    scout = TailGuardScout()
    wsol = "So11111111111111111111111111111111111111112"
    fake_scam = "8rhHmv27C59quUYMtB5W5spf4Megawo5XHxVwqgZxw8Z"
    rcpt = RawDataReceipt(
        endpoint="/test",
        fetched_at=datetime.now(UTC),
        sha256_prefix="abcd1234",
        status_code=200,
        latency_ms=10,
    )

    async def _mock_pools(_addr: str, page: int = 1):
        return [
            PoolSnapshot(
                pool_address="SpoofedPool",
                name="FAKE / SOL",
                dex="raydium",
                base_token_address=fake_scam,
                quote_token_address=wsol,
                reserve_usd=1_800_000_000.0,
                volume_h24_usd=100.0,
            ),
            PoolSnapshot(
                pool_address="RealSolUsdcPool",
                name="SOL / USDC",
                dex="orca",
                base_token_address=wsol,
                quote_token_address="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                reserve_usd=45_000_000.0,
                volume_h24_usd=120_000_000.0,
            ),
        ], rcpt

    async def _mock_info(addr: str):
        assert addr == wsol, f"Expected WSOL mint, got {addr}"
        return TokenInfoSnapshot(
            address=wsol,
            symbol="SOL",
            name="Solana",
            gt_score=89.6,
            holder_count=10,
            mint_authority="no",
            freeze_authority="no",
        ), rcpt

    async def _empty_list(*_a, **_kw):
        return [], rcpt

    scout.cg.get_token_pools = _mock_pools  # type: ignore[method-assign]
    scout.cg.get_token_info = _mock_info  # type: ignore[method-assign]
    scout.cg.get_top_holders = _empty_list  # type: ignore[method-assign]
    scout.cg.get_holders_chart = _empty_list  # type: ignore[method-assign]
    scout.cg.get_top_traders = _empty_list  # type: ignore[method-assign]
    scout.cg.get_pool_trades = _empty_list  # type: ignore[method-assign]
    scout.cg.get_pool_ohlcv = _empty_list  # type: ignore[method-assign]
    scout.cg.get_rwa_markets = _empty_list  # type: ignore[method-assign]

    report = await scout.inspect_token_address(wsol, use_llm=False)
    assert report.dossier.token_address == wsol
    assert report.dossier.pool_address == "RealSolUsdcPool"
    assert report.dossier.verdict == Verdict.ALLOW


def test_blinks_enforces_block_server_side_and_omits_raw_enum_codes() -> None:
    from datetime import datetime

    from app.agent.policy_gate import PolicyDecision
    from app.agent.scout import ScoutReport
    from app.coingecko.schemas import RawDataReceipt, TopTraderSnapshot
    from app.engine.grounding import GroundedBriefClaim, GroundingAuditResult
    from app.engine.rwa_hedge import HedgeRecommendation
    from app.main import app, scout

    rcpt = RawDataReceipt(
        endpoint="/onchain/test",
        fetched_at=datetime.now(UTC),
        sha256_prefix="blink1234",
        status_code=200,
        latency_ms=10,
    )
    blocked_dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(
            pool_address="RugPool111111111111111111111111111111111111",
            name="RUG / SOL",
            base_token_address=SAMPLE_MINT,
            reserve_usd=40_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address=SAMPLE_MINT, symbol="RUG", name="Rug", holder_count=50, mint_authority="no", freeze_authority="no"
        ),
        top_holders=[],
        top_traders=[
            TopTraderSnapshot(
                address="DumpWallet1",
                total_buy_count=0,
                total_buy_usd=0.0,
                total_sell_count=12,
                total_sell_usd=35_000.0,
            )
        ],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[rcpt],
    )
    assert blocked_dossier.verdict == Verdict.BLOCK

    fake_report = ScoutReport(
        dossier=blocked_dossier,
        hedge=HedgeRecommendation(
            should_hedge=True,
            suggested_hedge_allocation_pct=100,
            target_rwa_id="gold",
            target_symbol="XAUT0",
            target_name="Tokenized Gold",
            target_solana_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
            target_price_usd=2600.0,
            rationale="Rotate to RWA benchmark.",
        ),
        ai_brief=GroundedBriefClaim(
            claimed_verdict=Verdict.BLOCK,
            claimed_safety_score=blocked_dossier.safety_score,
            claimed_liquidity_usd=40_000.0,
            claimed_top10_non_lp_pct=0.0,
            claimed_zero_cost_dump_usd=35_000.0,
            summary="Blocked.",
        ),
        grounding_audit=GroundingAuditResult(
            passed=True,
            grounding_score=100,
            hallucination_detected=False,
            prompt_injection_detected=False,
            enforced_verdict=Verdict.BLOCK,
            corrected_summary="Blocked.",
        ),
        policy_preview=PolicyDecision(
            approved=False,
            decision="REJECTED",
            action="BLOCK",
            reasons=["FORENSICS_BLOCK"],
            enforced_verdict=Verdict.BLOCK,
            trade_amount_usd=25.0,
            daily_spent_usd=0.0,
            remaining_daily_cap_usd=2000.0,
            kill_switch_active=False,
            evaluated_at=datetime.now(UTC),
            decision_hash="deadbeef1234",
        ),
        model_used="deterministic-only",
    )

    orig_inspect = scout.inspect_token_address

    async def _mock_inspect(*_args, **_kwargs):
        return fake_report

    scout.inspect_token_address = _mock_inspect  # type: ignore[method-assign]
    try:
        client = TestClient(app)
        # OPTIONS preflight MUST include Solana Actions v2.1.3 CORS + Devnet-only CAIP-2 ID
        r_opt = client.options(
            f"/api/actions/tailguard/{SAMPLE_MINT}",
            headers={"Origin": "https://dial.to", "Access-Control-Request-Method": "GET"},
        )
        assert r_opt.status_code == 200
        assert r_opt.headers.get("X-Action-Version") == "2.1.3"
        assert r_opt.headers.get("X-Blockchain-Ids") == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
        assert r_opt.headers.get("Access-Control-Allow-Origin") == "*"

        # GET Blink card MUST omit buy buttons, include type=transaction, and NOT leak raw enums
        r_get = client.get(f"/api/actions/tailguard/{SAMPLE_MINT}")
        assert r_get.status_code == 200
        assert r_get.headers.get("X-Blockchain-Ids") == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
        body = r_get.json()
        assert "ZERO_COST_INSIDER_DUMP" not in body["description"]
        assert "LOW_LIQUIDITY" not in body["description"]
        assert all("Buy" not in a["label"] and "Validate & Log" not in a["label"] for a in body["links"]["actions"])
        assert all(a.get("type") == "transaction" for a in body["links"]["actions"])

        # Direct crafted POST ?mode=buy MUST return HTTP 403 (cannot bypass UI!)
        r_post = client.post(
            f"/api/actions/tailguard/{SAMPLE_MINT}?mode=buy&amount_usd=25&slippage_bps=100",
            json={"account": SAMPLE_OWNER},
        )
        assert r_post.status_code == 403

        # Stale dossier MUST also be rejected on POST ?mode=buy (cannot bypass freshness policy!)
        stale_dossier = blocked_dossier.model_copy(
            update={
                "verdict": Verdict.ALLOW,
                "hard_block_reasons": [],
                "freshness_status": "stale",
                "data_freshness_seconds": 500.0,
            }
        )
        stale_report = fake_report.model_copy(update={"dossier": stale_dossier})

        async def _mock_stale(*_args, **_kwargs):
            return stale_report

        scout.inspect_token_address = _mock_stale  # type: ignore[method-assign]
        r_stale_post = client.post(
            f"/api/actions/tailguard/{SAMPLE_MINT}?mode=buy&amount_usd=25&slippage_bps=100",
            json={"account": SAMPLE_OWNER},
        )
        assert r_stale_post.status_code == 403
    finally:
        scout.inspect_token_address = orig_inspect  # type: ignore[method-assign]


@pytest.mark.asyncio
async def test_phase05_request_scoped_policy_prevents_cross_user_mutation() -> None:
    from app.solana.anchor_guard import AnchorPolicyState

    base_gate = PolicyGate()
    assert base_gate.policy.kill_switch_active is False
    assert base_gate.policy.max_trade_size_usd == 500.0

    client = AnchorPolicyClient()

    async def _fake_pda(owner: str) -> AnchorPolicyState:
        return AnchorPolicyState(
            program_id=str(client.program_id),
            owner=owner,
            policy_pda="Pda1111111111111111111111111111111111111111",
            onchain_exists=True,
            cluster="devnet",
            max_trade_usd=50.0,
            daily_spend_cap_usd=100.0,
            daily_spent_usd=75.0,
            min_liquidity_usd=25_000.0,
            max_top10_pct=40.0,
            kill_switch=True,
        )

    client.fetch_policy_state = _fake_pda  # type: ignore[method-assign]
    scoped = await client.resolve_request_policy_gate(base_gate, SAMPLE_OWNER)

    # Scoped gate reflects caller's onchain PDA + daily spent
    assert scoped.policy.kill_switch_active is True
    assert scoped.policy.max_trade_size_usd == 50.0
    assert scoped.daily_spent_usd == 75.0

    # Global base_gate MUST remain completely unmutated for other users
    assert base_gate.policy.kill_switch_active is False
    assert base_gate.policy.max_trade_size_usd == 500.0
    assert base_gate.daily_spent_usd == 0.0


@pytest.mark.asyncio
async def test_phase05_anchor_rpc_error_surfacing_and_effective_top10_encoding() -> None:
    import struct

    client = AnchorPolicyClient()

    async def _boom(*_a, **_kw):
        raise RuntimeError("RPC 503 CG-secretLeak999999")

    client._rpc = _boom  # type: ignore[method-assign]
    state = await client.fetch_policy_state(SAMPLE_OWNER)
    assert state.onchain_exists is False
    assert state.rpc_error is not None
    assert "CG-secretLeak" not in state.rpc_error
    assert "[REDACTED]" in state.rpc_error

    # Empty blockhash MUST raise rather than silently using Hash.default()
    async def _empty_bh(*_a, **_kw):
        return {"result": {"value": {}}}

    client._rpc = _empty_bh  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="blockhash"):
        await client.get_recent_blockhash()

    # Effective top10 falls back to token_info.top_10_holder_pct when non_lp_top_10_pct is 0
    async def _fake_bh() -> Hash:
        return Hash.default()

    client.get_recent_blockhash = _fake_bh  # type: ignore[method-assign]
    dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(
            pool_address="P1",
            name="CLEAN / USDC",
            base_token_address=SAMPLE_MINT,
            reserve_usd=200_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address=SAMPLE_MINT,
            symbol="CLEAN",
            gt_score=85.0,
            holder_count=2000,
            top_10_holder_pct=21.5,
            mint_authority="no",
            freeze_authority="no",
        ),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
    )
    assert dossier.metrics.non_lp_top_10_pct == 0.0
    assert dossier.metrics.top_10_holder_pct == 21.5
    unsigned = await client.build_record_audit_tx(SAMPLE_OWNER, dossier, trade_amount_usd=50.0)
    raw_tx = base64.b64decode(unsigned.transaction_base64)
    # 21.5% -> 2150 bps (little-endian uint16) MUST appear in compiled instruction bytes
    assert struct.pack("<H", 2150) in raw_tx


def test_phase05_policy_admin_token_bounds_and_anchor_audit_tx_policy_gate() -> None:
    from datetime import datetime

    from app.agent.policy_gate import PolicyDecision
    from app.agent.scout import ScoutReport
    from app.coingecko.schemas import RawDataReceipt
    from app.config import settings
    from app.engine.grounding import GroundedBriefClaim, GroundingAuditResult
    from app.engine.rwa_hedge import HedgeRecommendation
    from app.main import anchor_client, app, scout
    from app.solana.anchor_guard import AnchorPolicyState

    client = TestClient(app)

    # 1. Invalid max_data_age_seconds and daily_spend_cap < max_trade_size rejected HTTP 400
    r_age = client.put(
        "/api/v1/policy",
        json={**PolicyThresholds().model_dump(), "max_data_age_seconds": 99_999},
    )
    assert r_age.status_code == 400

    r_cap = client.put(
        "/api/v1/policy",
        json={**PolicyThresholds().model_dump(), "max_trade_size_usd": 1000.0, "daily_spend_cap_usd": 500.0},
    )
    assert r_cap.status_code == 400

    # 2. When POLICY_ADMIN_TOKEN is set, policy/kill-switch mutations require header
    orig_token = settings.policy_admin_token
    try:
        settings.policy_admin_token = "super-secret-admin-token"
        r_no_auth = client.post("/api/v1/policy/kill-switch", json={"active": True})
        assert r_no_auth.status_code == 403

        r_bad_auth = client.post(
            "/api/v1/policy/kill-switch",
            json={"active": True},
            headers={"X-TailGuard-Admin-Token": "wrong"},
        )
        assert r_bad_auth.status_code == 403

        r_ok_auth = client.post(
            "/api/v1/policy/kill-switch",
            json={"active": False},
            headers={"X-TailGuard-Admin-Token": "super-secret-admin-token"},
        )
        assert r_ok_auth.status_code == 200
    finally:
        settings.policy_admin_token = orig_token

    # 3. /api/v1/solana/anchor/audit-tx MUST reject stale dossier before building execution tx
    rcpt = RawDataReceipt(
        endpoint="/onchain/test",
        fetched_at=datetime.now(UTC),
        sha256_prefix="stale999",
        status_code=200,
        latency_ms=10,
    )
    stale_dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(
            pool_address="P1",
            name="CLEAN / USDC",
            base_token_address=SAMPLE_MINT,
            reserve_usd=250_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address=SAMPLE_MINT, symbol="CLEAN", gt_score=85.0, holder_count=5000, mint_authority="no", freeze_authority="no"
        ),
        top_holders=[],
        top_traders=[],
        recent_trades=[],
        ohlcv_1m=[],
        receipts=[rcpt],
    ).model_copy(update={"freshness_status": "stale", "data_freshness_seconds": 500.0})

    stale_report = ScoutReport(
        dossier=stale_dossier,
        hedge=HedgeRecommendation(
            should_hedge=False,
            suggested_hedge_allocation_pct=15,
            target_rwa_id="usdc",
            target_symbol="USDC",
            target_name="USD Coin",
            target_solana_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
            target_price_usd=1.0,
            rationale="Recommendation only.",
        ),
        ai_brief=GroundedBriefClaim(
            claimed_verdict=Verdict.ALLOW,
            claimed_safety_score=stale_dossier.safety_score,
            claimed_liquidity_usd=250_000.0,
            claimed_top10_non_lp_pct=0.0,
            claimed_zero_cost_dump_usd=0.0,
            summary="Stale.",
        ),
        grounding_audit=GroundingAuditResult(
            passed=True,
            grounding_score=100,
            hallucination_detected=False,
            prompt_injection_detected=False,
            enforced_verdict=Verdict.ALLOW,
            corrected_summary="Stale.",
        ),
        policy_preview=PolicyDecision(
            approved=False,
            decision="REJECTED",
            action="BLOCK",
            reasons=["STALE_DATA_BLOCK"],
            enforced_verdict=Verdict.ALLOW,
            trade_amount_usd=50.0,
            daily_spent_usd=0.0,
            remaining_daily_cap_usd=2000.0,
            kill_switch_active=False,
            evaluated_at=datetime.now(UTC),
            decision_hash="stalehash1234",
        ),
        model_used="deterministic-only",
    )

    orig_inspect = scout.inspect_token_address
    orig_fetch_pda = anchor_client.fetch_policy_state

    async def _mock_inspect(*_a, **_kw):
        return stale_report

    async def _mock_no_pda(owner: str):
        return AnchorPolicyState(
            program_id=str(anchor_client.program_id),
            owner=owner,
            policy_pda="Pda1111111111111111111111111111111111111111",
            onchain_exists=False,
            cluster="devnet",
        )

    scout.inspect_token_address = _mock_inspect  # type: ignore[method-assign]
    anchor_client.fetch_policy_state = _mock_no_pda  # type: ignore[method-assign]
    try:
        r_audit = client.post(
            "/api/v1/solana/anchor/audit-tx",
            json={"owner": SAMPLE_OWNER, "token_address": SAMPLE_MINT, "trade_amount_usd": 50.0},
        )
        assert r_audit.status_code == 403
        assert "STALE_DATA_BLOCK" in r_audit.json()["detail"]
    finally:
        scout.inspect_token_address = orig_inspect  # type: ignore[method-assign]
        anchor_client.fetch_policy_state = orig_fetch_pda  # type: ignore[method-assign]


@pytest.mark.asyncio
async def test_phase05_coingecko_schema_nan_guard_retry_after_and_inflight_dedup() -> None:
    import asyncio

    import httpx

    from app.coingecko.client import CoinGeckoAnalystClient
    from app.coingecko.schemas import to_float, to_int

    # 1. NaN / Inf strings safely return defaults
    assert to_float("NaN", default=0.0) == 0.0
    assert to_float("inf", default=-1.0) == -1.0
    assert to_int("inf", default=0) == 0
    assert to_int("NaN", default=6) == 6

    # 2. Retry-After header respected & clamped
    req = httpx.Request("GET", "https://pro-api.coingecko.com/api/v3/ping")
    r_429 = httpx.Response(429, headers={"Retry-After": "2.5"}, request=req)
    assert CoinGeckoAnalystClient._retry_after_seconds(r_429, 0) == 2.5
    r_429_big = httpx.Response(429, headers={"Retry-After": "999"}, request=req)
    assert CoinGeckoAnalystClient._retry_after_seconds(r_429_big, 0) == 5.0

    # 3. Concurrent identical requests coalesce into 1 upstream call
    cg = CoinGeckoAnalystClient(api_key="test")
    calls = 0

    async def _fake_get(path: str, params=None):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("GET", f"https://example.com{path}"))

    class _FakeHttp:
        is_closed = False

        async def get(self, path: str, params=None):
            return await _fake_get(path, params=params)

    cg._client = _FakeHttp()  # type: ignore[assignment]
    res1, res2 = await asyncio.gather(cg._request("/ping"), cg._request("/ping"))
    assert calls == 1
    assert res1[0] == {"ok": True}
    assert res2[0] == {"ok": True}


@pytest.mark.asyncio
async def test_phase05_telegram_killswitch_respects_configured_chat_id() -> None:
    from app.agent.scout import TailGuardScout
    from app.config import settings

    scout = TailGuardScout()
    bot = TailGuardTelegramBot(scout)
    orig_chat = settings.telegram_chat_id
    try:
        settings.telegram_chat_id = "123456789"
        denied = await bot.handle_command("/killswitch on", chat_id="999999999")
        assert "Unauthorized" in denied
        assert scout.policy_gate.policy.kill_switch_active is False

        allowed = await bot.handle_command("/killswitch on", chat_id="123456789")
        assert "ENGAGED" in allowed
        assert scout.policy_gate.policy.kill_switch_active is True
    finally:
        settings.telegram_chat_id = orig_chat


@pytest.mark.asyncio
async def test_jupiter_router_supports_sol_and_usdt_input_currencies(monkeypatch) -> None:
    from datetime import datetime

    from app.coingecko.schemas import RawDataReceipt, TokenHolder, TopTraderSnapshot, TradeRecord
    from app.solana.jupiter import SOL_MINT, USDT_MINT, JupiterQuote

    router = JupiterRouter()
    gate = PolicyGate()
    captured: list[tuple[str, int]] = []

    async def fake_quote(*, input_mint: str, output_mint: str, amount_atomic: int, slippage_bps: int = 100):
        captured.append((input_mint, amount_atomic))
        return JupiterQuote(
            input_mint=input_mint,
            output_mint=output_mint,
            in_amount=str(amount_atomic),
            out_amount="250000000",
            price_impact_pct=0.12,
            slippage_bps=slippage_bps,
            route_labels=["Orca"],
        )

    monkeypatch.setattr(router, "get_quote", fake_quote)

    now_rcpt = RawDataReceipt(
        endpoint="/onchain/networks/solana/tokens/jup/info",
        fetched_at=datetime.now(UTC),
        sha256_prefix="multi1234567890",
        status_code=200,
        latency_ms=10.0,
    )
    clean_dossier = ForensicsEngine().evaluate(
        pool=PoolSnapshot(
            pool_address="PoolCleanMulti1111111111111111111111111111",
            name="JUP / USDC",
            dex="orca",
            base_token_address=SAMPLE_MINT,
            base_price_usd=1.0,
            reserve_usd=450_000.0,
            volume_h24_usd=350_000.0,
        ),
        token_info=TokenInfoSnapshot(
            address=SAMPLE_MINT,
            symbol="JUP",
            name="Jupiter",
            decimals=6,
            holder_count=25_000,
            gt_score=90.0,
            mint_authority="no",
            freeze_authority="no",
            is_honeypot="no",
        ),
        top_holders=[
            TokenHolder(rank=1, address="WalletA", percentage=4.0),
            TokenHolder(rank=2, address="WalletB", percentage=3.0),
        ],
        top_traders=[
            TopTraderSnapshot(
                address="TraderA",
                total_buy_count=5,
                total_buy_usd=4_000.0,
                total_sell_count=2,
                total_sell_usd=2_000.0,
            )
        ],
        recent_trades=[
            TradeRecord(
                tx_hash="tx1",
                block_timestamp=datetime.now(UTC).isoformat(),
                kind="buy",
                volume_usd=500.0,
                wallet_address="BuyerWallet1",
                is_anomalous=False,
            )
        ],
        ohlcv_1m=[],
        receipts=[now_rcpt],
    )
    assert clean_dossier.verdict == Verdict.ALLOW

    res_sol = await router.prepare_guarded_swap(
        policy_gate=gate,
        dossier=clean_dossier,
        amount_usd=100.0,
        input_currency="SOL",
        input_amount_ui=0.5,
    )
    assert res_sol.approved is True
    assert captured[-1] == (SOL_MINT, 500_000_000)

    res_usdt = await router.prepare_guarded_swap(
        policy_gate=gate,
        dossier=clean_dossier,
        amount_usd=75.0,
        input_currency="USDT",
        input_amount_ui=75.0,
    )
    assert res_usdt.approved is True
    assert captured[-1] == (USDT_MINT, 75_000_000)

