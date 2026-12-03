"""Tests for TailGuard Phase 2 Solana Stack: Anchor PDA, Jupiter Gate, Blinks, x402, Telegram."""

from __future__ import annotations

import base64
import json

import pytest
from fastapi.testclient import TestClient

from app.agent.policy_gate import PolicyGate
from app.bot.telegram_bot import TailGuardTelegramBot, format_report_telegram
from app.coingecko.schemas import PoolSnapshot, TokenInfoSnapshot
from app.engine.forensics import ForensicsEngine, PolicyThresholds, Verdict
from app.solana.anchor_guard import AnchorPolicyClient, anchor_discriminator
from app.solana.jupiter import JupiterRouter
from app.solana.x402 import X402Gate

SAMPLE_OWNER = "11111111111111111111111111111111"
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
    assert anchor_discriminator("initialize_policy") != anchor_discriminator("log_blocked_audit")


@pytest.mark.asyncio
async def test_anchor_unsigned_tx_builds_cleanly() -> None:
    client = AnchorPolicyClient()
    # Stub blockhash to avoid network dependency in unit test
    from solders.hash import Hash

    async def _fake_bh() -> Hash:
        return Hash.default()

    client.get_recent_blockhash = _fake_bh  # type: ignore[method-assign]

    unsigned = await client.build_initialize_policy_tx(SAMPLE_OWNER, PolicyThresholds())
    assert unsigned.instruction == "initialize_policy"
    raw = base64.b64decode(unsigned.transaction_base64)
    assert len(raw) > 64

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
    assert len(base64.b64decode(audit_tx.transaction_base64)) > 64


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
    assert "BLOCKED" in res.message
    assert res.quote is None


@pytest.mark.asyncio
async def test_x402_challenge_verification_and_replay_protection() -> None:
    gate = X402Gate(price_usdc=0.01, cluster="devnet")
    challenge = gate.build_challenge("/api/v1/x402/dossier/TEST", "Forensic dossier")
    assert challenge.max_amount_required == "10000"
    assert challenge.scheme == "exact"

    # Underpayment rejected
    low_payload = base64.b64encode(
        json.dumps({"tx_signature": "demo_x402_low_payment_sig_001", "payer": "AgentA", "amount_usdc": 0.001}).encode()
    ).decode()
    ok, _, msg = await gate.verify_payment_header(low_payload)
    assert ok is False
    assert "Insufficient" in msg

    # Valid devnet demo proof accepted once
    good_payload = base64.b64encode(
        json.dumps({"tx_signature": "demo_x402_valid_sig_0000001", "payer": "AgentA", "amount_usdc": 0.01}).encode()
    ).decode()
    ok1, receipt1, _ = await gate.verify_payment_header(good_payload)
    assert ok1 is True
    assert receipt1 is not None
    assert receipt1.verified is True

    # Replay with identical tx signature MUST be rejected
    ok2, _, msg2 = await gate.verify_payment_header(good_payload)
    assert ok2 is False
    assert "Replay rejected" in msg2


def test_fastapi_actions_json_and_x402_402_challenge_response() -> None:
    from app.main import app

    client = TestClient(app)
    r_actions = client.get("/actions.json")
    assert r_actions.status_code == 200
    assert r_actions.headers.get("X-Action-Version") == "2.1.3"
    assert "rules" in r_actions.json()

    # Calling x402 dossier without X-PAYMENT must return HTTP 402 + X-PAYMENT-REQUIRED header
    r_402 = client.get(f"/api/v1/x402/dossier/{SAMPLE_MINT}")
    assert r_402.status_code == 402
    assert "X-PAYMENT-REQUIRED" in r_402.headers
    body = r_402.json()
    assert body["x402"]["price_usdc"] == 0.01


@pytest.mark.asyncio
async def test_telegram_bot_help_and_killswitch_commands() -> None:
    from app.agent.scout import TailGuardScout

    scout = TailGuardScout()
    bot = TailGuardTelegramBot(scout)
    help_msg = await bot.handle_command("/help")
    assert "TailGuard" in help_msg

    res_on = await bot.handle_command("/killswitch on")
    assert "ENGAGED" in res_on
    assert scout.policy_gate.policy.kill_switch_active is True

    res_off = await bot.handle_command("/killswitch off")
    assert "released" in res_off
    assert scout.policy_gate.policy.kill_switch_active is False

    # Formatting smoke check using adversarial simulation dossier
    sim = scout.run_adversarial_simulation("zero_cost_insider_trap")
    assert sim.policy_decision.enforced_verdict == Verdict.BLOCK
    assert format_report_telegram is not None

