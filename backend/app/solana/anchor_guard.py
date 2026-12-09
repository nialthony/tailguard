"""Python bridge to the TailGuard Anchor PolicyGuard program using `solders`."""

from __future__ import annotations

import base64
import hashlib
import struct
from typing import TYPE_CHECKING, Any

import httpx
from pydantic import BaseModel
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.message import MessageV0
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.system_program import ID as SYSTEM_PROGRAM_ID
from solders.transaction import VersionedTransaction

from app.config import settings
from app.engine.forensics import ForensicDossier, PolicyThresholds, Verdict
from app.security import sanitize_error_message

if TYPE_CHECKING:
    from app.agent.policy_gate import PolicyGate

DEFAULT_PROGRAM_ID = "9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM"

VERDICT_CODE_MAP = {
    Verdict.ALLOW: 0,
    Verdict.CAUTION: 1,
    Verdict.BLOCK: 2,
    Verdict.UNKNOWN: 2,  # Fail-closed onchain
}


def anchor_discriminator(ix_name: str) -> bytes:
    """Standard Anchor 8-byte instruction discriminator: sha256('global:<ix_name>')[:8]."""
    return hashlib.sha256(f"global:{ix_name}".encode()).digest()[:8]


class AnchorPolicyState(BaseModel):
    program_id: str
    owner: str
    policy_pda: str
    onchain_exists: bool = False
    cluster: str = "devnet"
    agent_signer: str | None = None
    max_trade_usd: float | None = None
    daily_spend_cap_usd: float | None = None
    daily_spent_usd: float | None = None
    min_liquidity_usd: float | None = None
    max_top10_pct: float | None = None
    kill_switch: bool | None = None
    total_audits: int = 0
    total_blocks: int = 0
    rpc_error: str | None = None


class UnsignedAnchorTx(BaseModel):
    instruction: str
    program_id: str
    policy_pda: str
    receipt_pda: str | None = None
    transaction_base64: str
    cluster: str


class AnchorPolicyClient:
    """Derives PDAs, reads onchain PolicyConfig accounts, and builds unsigned Anchor txs."""

    def __init__(
        self,
        program_id: str | None = None,
        rpc_url: str | None = None,
        cluster: str | None = None,
    ) -> None:
        raw_id = (program_id or settings.tailguard_policy_program_id or DEFAULT_PROGRAM_ID).strip()
        self.program_id = Pubkey.from_string(raw_id)
        self.rpc_url = rpc_url or settings.solana_rpc_url
        self.cluster = cluster or settings.solana_cluster

    def derive_policy_pda(self, owner: str) -> tuple[Pubkey, int]:
        owner_pk = Pubkey.from_string(owner)
        return Pubkey.find_program_address([b"policy", bytes(owner_pk)], self.program_id)

    def derive_receipt_pda(self, policy_pda: Pubkey, dossier_hash_hex: str) -> tuple[Pubkey, int]:
        hash_bytes = hashlib.sha256(dossier_hash_hex.encode("utf-8")).digest()
        return Pubkey.find_program_address(
            [b"receipt", bytes(policy_pda), hash_bytes[:16]],
            self.program_id,
        )

    async def _rpc(self, method: str, params: list[Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0)) as client:
            resp = await client.post(
                self.rpc_url,
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            )
            resp.raise_for_status()
            return resp.json()

    async def get_sol_balance(self, address: str) -> float:
        pk = Pubkey.from_string(address)
        data = await self._rpc("getBalance", [str(pk), {"commitment": "confirmed"}])
        lamports = int(((data.get("result") or {}).get("value")) or 0)
        return round(lamports / 1_000_000_000, 6)

    async def get_signature_status(self, signature: str) -> dict[str, Any]:
        """Verify actual onchain confirmation status on Solana RPC (submitted vs confirmed vs failed)."""
        sig = str(Signature.from_string(signature.strip()))
        data = await self._rpc(
            "getSignatureStatuses",
            [[sig], {"searchTransactionHistory": True}],
        )
        values = (data.get("result") or {}).get("value") or []
        entry = values[0] if values else None
        if entry is None:
            return {
                "signature": sig,
                "cluster": self.cluster,
                "status": "submitted",
                "confirmed": False,
                "slot": None,
                "err": None,
            }
        err = entry.get("err")
        conf = entry.get("confirmationStatus") or "processed"
        if err is not None:
            return {
                "signature": sig,
                "cluster": self.cluster,
                "status": "failed",
                "confirmed": False,
                "slot": entry.get("slot"),
                "err": err,
            }
        is_confirmed = conf in ("confirmed", "finalized")
        return {
            "signature": sig,
            "cluster": self.cluster,
            "status": conf if is_confirmed else "submitted",
            "confirmed": is_confirmed,
            "slot": entry.get("slot"),
            "err": None,
        }

    async def get_recent_blockhash(self) -> Hash:
        data = await self._rpc("getLatestBlockhash", [{"commitment": "confirmed"}])
        bh = ((data.get("result") or {}).get("value") or {}).get("blockhash")
        if not bh:
            raise RuntimeError("Solana RPC did not return a recent blockhash.")
        return Hash.from_string(bh)

    async def fetch_policy_state(self, owner: str) -> AnchorPolicyState:
        pda, _ = self.derive_policy_pda(owner)
        base = AnchorPolicyState(
            program_id=str(self.program_id),
            owner=owner,
            policy_pda=str(pda),
            cluster=self.cluster,
        )
        try:
            res = await self._rpc(
                "getAccountInfo",
                [str(pda), {"encoding": "base64", "commitment": "confirmed"}],
            )
            val = (res.get("result") or {}).get("value")
            if not val or not val.get("data"):
                return base
            raw = base64.b64decode(val["data"][0])
            # 8-byte Anchor discriminator + PolicyConfig layout
            if len(raw) < 8 + 32 + 32 + 8 * 4 + 8 + 2 + 1 + 8 + 8 + 1:
                return base
            offset = 8
            owner_bytes = raw[offset : offset + 32]
            offset += 32
            agent_bytes = raw[offset : offset + 32]
            offset += 32
            (
                max_trade_cents,
                daily_cap_cents,
                daily_spent_cents,
                _last_reset_day,
                min_liq_usd,
                max_top10_bps,
                kill_switch,
                total_audits,
                total_blocks,
            ) = struct.unpack_from("<QQQqQHBQQ", raw, offset)
            return AnchorPolicyState(
                program_id=str(self.program_id),
                owner=str(Pubkey.from_bytes(owner_bytes)),
                policy_pda=str(pda),
                onchain_exists=True,
                cluster=self.cluster,
                agent_signer=str(Pubkey.from_bytes(agent_bytes)),
                max_trade_usd=round(max_trade_cents / 100.0, 2),
                daily_spend_cap_usd=round(daily_cap_cents / 100.0, 2),
                daily_spent_usd=round(daily_spent_cents / 100.0, 2),
                min_liquidity_usd=float(min_liq_usd),
                max_top10_pct=round(max_top10_bps / 100.0, 2),
                kill_switch=bool(kill_switch),
                total_audits=total_audits,
                total_blocks=total_blocks,
            )
        except Exception as exc:
            return base.model_copy(update={"rpc_error": sanitize_error_message(exc)})

    async def build_initialize_policy_tx(
        self,
        owner: str,
        policy: PolicyThresholds,
        agent_signer: str | None = None,
    ) -> UnsignedAnchorTx:
        owner_pk = Pubkey.from_string(owner)
        agent_pk = Pubkey.from_string(agent_signer or owner)
        policy_pda, _ = self.derive_policy_pda(owner)

        ix_data = (
            anchor_discriminator("initialize_policy")
            + bytes(agent_pk)
            + struct.pack(
                "<QQQH",
                round(policy.max_trade_size_usd * 100),
                round(policy.daily_spend_cap_usd * 100),
                round(policy.min_liquidity_usd),
                round(policy.max_top10_non_lp_pct * 100),
            )
        )
        ix = Instruction(
            program_id=self.program_id,
            accounts=[
                AccountMeta(pubkey=owner_pk, is_signer=True, is_writable=True),
                AccountMeta(pubkey=policy_pda, is_signer=False, is_writable=True),
                AccountMeta(pubkey=SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
            ],
            data=ix_data,
        )
        bh = await self.get_recent_blockhash()
        msg = MessageV0.try_compile(owner_pk, [ix], [], bh)
        tx = VersionedTransaction.populate(msg, [Signature.default()])  # unsigned placeholder sig
        return UnsignedAnchorTx(
            instruction="initialize_policy",
            program_id=str(self.program_id),
            policy_pda=str(policy_pda),
            transaction_base64=base64.b64encode(bytes(tx)).decode("ascii"),
            cluster=self.cluster,
        )

    async def build_update_policy_tx(
        self,
        owner: str,
        policy: PolicyThresholds,
        agent_signer: str | None = None,
    ) -> UnsignedAnchorTx:
        owner_pk = Pubkey.from_string(owner)
        agent_pk = Pubkey.from_string(agent_signer or owner)
        policy_pda, _ = self.derive_policy_pda(owner)

        ix_data = (
            anchor_discriminator("update_policy")
            + bytes(agent_pk)
            + struct.pack(
                "<QQQH",
                round(policy.max_trade_size_usd * 100),
                round(policy.daily_spend_cap_usd * 100),
                round(policy.min_liquidity_usd),
                round(policy.max_top10_non_lp_pct * 100),
            )
        )
        ix = Instruction(
            program_id=self.program_id,
            accounts=[
                AccountMeta(pubkey=owner_pk, is_signer=True, is_writable=False),
                AccountMeta(pubkey=policy_pda, is_signer=False, is_writable=True),
            ],
            data=ix_data,
        )
        bh = await self.get_recent_blockhash()
        msg = MessageV0.try_compile(owner_pk, [ix], [], bh)
        tx = VersionedTransaction.populate(msg, [Signature.default()])
        return UnsignedAnchorTx(
            instruction="update_policy",
            program_id=str(self.program_id),
            policy_pda=str(policy_pda),
            transaction_base64=base64.b64encode(bytes(tx)).decode("ascii"),
            cluster=self.cluster,
        )

    async def build_set_kill_switch_tx(
        self,
        owner: str,
        active: bool,
    ) -> UnsignedAnchorTx:
        owner_pk = Pubkey.from_string(owner)
        policy_pda, _ = self.derive_policy_pda(owner)
        ix_data = anchor_discriminator("set_kill_switch") + struct.pack("<?", bool(active))
        ix = Instruction(
            program_id=self.program_id,
            accounts=[
                AccountMeta(pubkey=owner_pk, is_signer=True, is_writable=False),
                AccountMeta(pubkey=policy_pda, is_signer=False, is_writable=True),
            ],
            data=ix_data,
        )
        bh = await self.get_recent_blockhash()
        msg = MessageV0.try_compile(owner_pk, [ix], [], bh)
        tx = VersionedTransaction.populate(msg, [Signature.default()])
        return UnsignedAnchorTx(
            instruction="set_kill_switch",
            program_id=str(self.program_id),
            policy_pda=str(policy_pda),
            transaction_base64=base64.b64encode(bytes(tx)).decode("ascii"),
            cluster=self.cluster,
        )

    async def build_record_audit_tx(
        self,
        owner: str,
        dossier: ForensicDossier,
        trade_amount_usd: float,
        is_defensive_hedge: bool = False,
    ) -> UnsignedAnchorTx:
        owner_pk = Pubkey.from_string(owner)
        policy_pda, _ = self.derive_policy_pda(owner)
        receipt_pda, _ = self.derive_receipt_pda(policy_pda, dossier.dossier_hash)
        token_pk = Pubkey.from_string(dossier.token_address)
        hash_bytes = hashlib.sha256(dossier.dossier_hash.encode("utf-8")).digest()

        effective_top10_pct = (
            dossier.metrics.non_lp_top_10_pct
            if dossier.metrics.non_lp_top_10_pct > 0
            else dossier.metrics.top_10_holder_pct
        )
        observed_top10_bps = max(0, min(10_000, round(effective_top10_pct * 100)))
        observed_liq_usd = max(0, round(dossier.metrics.liquidity_usd))
        amount_cents = max(0, round(trade_amount_usd * 100))

        if dossier.verdict in (Verdict.BLOCK, Verdict.UNKNOWN) and not is_defensive_hedge:
            ix_name = "log_blocked_audit"
            ix_data = (
                anchor_discriminator(ix_name)
                + hash_bytes
                + bytes(token_pk)
                + struct.pack(
                    "<BQHQ",
                    int(dossier.safety_score),
                    observed_liq_usd,
                    observed_top10_bps,
                    amount_cents,
                )
            )
        else:
            ix_name = "validate_and_record_execution"
            ix_data = (
                anchor_discriminator(ix_name)
                + hash_bytes
                + bytes(token_pk)
                + struct.pack(
                    "<BBQHQ?",
                    int(dossier.safety_score),
                    VERDICT_CODE_MAP[dossier.verdict],
                    observed_liq_usd,
                    observed_top10_bps,
                    amount_cents,
                    bool(is_defensive_hedge),
                )
            )

        ix = Instruction(
            program_id=self.program_id,
            accounts=[
                AccountMeta(pubkey=owner_pk, is_signer=True, is_writable=True),
                AccountMeta(pubkey=policy_pda, is_signer=False, is_writable=True),
                AccountMeta(pubkey=receipt_pda, is_signer=False, is_writable=True),
                AccountMeta(pubkey=SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
            ],
            data=ix_data,
        )
        bh = await self.get_recent_blockhash()
        msg = MessageV0.try_compile(owner_pk, [ix], [], bh)
        tx = VersionedTransaction.populate(msg, [Signature.default()])
        return UnsignedAnchorTx(
            instruction=ix_name,
            program_id=str(self.program_id),
            policy_pda=str(policy_pda),
            receipt_pda=str(receipt_pda),
            transaction_base64=base64.b64encode(bytes(tx)).decode("ascii"),
            cluster=self.cluster,
        )

    async def resolve_request_policy_gate(
        self,
        base_gate: PolicyGate,
        owner_pk: str,
    ) -> PolicyGate:
        """Build a request-scoped PolicyGate merged with caller's Devnet PolicyConfig PDA.

        Never mutates the global PolicyGate singleton (prevents cross-user policy leakage).
        """
        if not owner_pk:
            return base_gate.for_request()
        onchain_state = await self.fetch_policy_state(owner_pk)
        if not onchain_state.onchain_exists:
            return base_gate.for_request()
        base = base_gate.policy
        synced = base.model_copy(
            update={
                "max_trade_size_usd": onchain_state.max_trade_usd or base.max_trade_size_usd,
                "daily_spend_cap_usd": onchain_state.daily_spend_cap_usd or base.daily_spend_cap_usd,
                "min_liquidity_usd": (
                    onchain_state.min_liquidity_usd
                    if onchain_state.min_liquidity_usd is not None
                    else base.min_liquidity_usd
                ),
                "max_top10_non_lp_pct": onchain_state.max_top10_pct or base.max_top10_non_lp_pct,
                "kill_switch_active": bool(base.kill_switch_active or onchain_state.kill_switch),
            }
        )
        return base_gate.for_request(
            policy=synced,
            onchain_daily_spent_usd=onchain_state.daily_spent_usd,
        )
