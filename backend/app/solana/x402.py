"""Real x402 HTTP 402 Micropayment Gate on Solana Devnet/Mainnet with Strict Onchain RPC Verification."""

from __future__ import annotations

import base64
import hashlib
import json
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import httpx
from pydantic import BaseModel
from solders.hash import Hash
from solders.message import MessageV0
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.system_program import TransferParams, transfer
from solders.transaction import VersionedTransaction

from app.config import settings

if TYPE_CHECKING:
    from app.storage import TailGuardStore

SOLANA_USDC_MINT_MAINNET = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOLANA_USDC_MINT_DEVNET = "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
# Real TailGuard Devnet treasury wallet (deployed owner of 9EazfSmrTX5UbMmMnVs5pyqPD6fLniVnjEEFiFg56vwM)
DEFAULT_DEVNET_TREASURY = "3TVp4pHfVzU8oapZUkVtmBhd2EVMjCTkeZ7MPkhH9VRB"
# Minimum native SOL payment accepted on Devnet (0.0001 SOL = 100,000 lamports, ~$0.01 equivalent)
DEVNET_SOL_LAMPORTS_PRICE = 100_000
MAX_TX_AGE_SECONDS = 1800  # 30-minute freshness window


class X402Challenge(BaseModel):
    x402_version: int = 1
    scheme: str = "exact"
    network: str
    cluster: str
    asset: str
    max_amount_required: str  # atomic micro-USDC (6 decimals)
    price_usdc: float
    devnet_sol_lamports: int = DEVNET_SOL_LAMPORTS_PRICE
    pay_to: str
    resource: str
    description: str


class X402PaymentReceipt(BaseModel):
    verified: bool
    mode: str  # "onchain_usdc_rpc" | "onchain_sol_rpc"
    tx_signature: str
    payer: str
    pay_to: str
    amount_settled: str
    network: str
    slot: int = 0
    verified_at: datetime
    receipt_hash: str


class UnsignedX402PaymentTx(BaseModel):
    payer: str
    pay_to: str
    lamports: int
    sol_amount: float
    cluster: str
    transaction_base64: str


class X402Gate:
    """Enforces HTTP 402 Payment Required with strict onchain Solana RPC settlement verification.

    Security invariants:
    1. NO unverified demo bypass strings accepted.
    2. Verifies onchain `meta.err is None` via Solana JSON-RPC `getTransaction`.
    3. Verifies actual recipient (`pay_to`) received >= required USDC micro-units OR >= required SOL lamports.
    4. Verifies transaction freshness (`blockTime` within 30 minutes).
    5. Enforces single-use replay protection on transaction signatures.
    """

    def __init__(
        self,
        *,
        receiver_wallet: str | None = None,
        price_usdc: float | None = None,
        cluster: str | None = None,
        rpc_url: str | None = None,
        store: TailGuardStore | None = None,
    ) -> None:
        self.receiver_wallet = (
            receiver_wallet or settings.x402_receiver_wallet or DEFAULT_DEVNET_TREASURY
        ).strip()
        self.price_usdc = price_usdc if price_usdc is not None else settings.x402_price_usdc
        self.cluster = cluster or settings.solana_cluster
        self.rpc_url = rpc_url or settings.solana_rpc_url
        self._store = store
        self._used_signatures: set[str] = set()

    @property
    def usdc_mint(self) -> str:
        return SOLANA_USDC_MINT_MAINNET if self.cluster == "mainnet-beta" else SOLANA_USDC_MINT_DEVNET

    @property
    def network_caip2(self) -> str:
        return (
            "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"
            if self.cluster == "mainnet-beta"
            else "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
        )

    def build_challenge(self, resource: str, description: str) -> X402Challenge:
        atomic = str(max(1, round(self.price_usdc * 1_000_000)))
        return X402Challenge(
            network=self.network_caip2,
            cluster=self.cluster,
            asset=self.usdc_mint,
            max_amount_required=atomic,
            price_usdc=self.price_usdc,
            devnet_sol_lamports=DEVNET_SOL_LAMPORTS_PRICE,
            pay_to=self.receiver_wallet,
            resource=resource,
            description=description,
        )

    def encode_challenge_header(self, challenge: X402Challenge) -> str:
        return base64.b64encode(challenge.model_dump_json().encode()).decode("ascii")

    async def build_devnet_payment_tx(self, payer: str) -> UnsignedX402PaymentTx:
        """Builds a real unsigned Solana SystemProgram.transfer tx to pay the x402 fee on Devnet."""
        payer_pk = Pubkey.from_string(payer)
        to_pk = Pubkey.from_string(self.receiver_wallet)

        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0)) as client:
            resp = await client.post(
                self.rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getLatestBlockhash",
                    "params": [{"commitment": "confirmed"}],
                },
            )
            resp.raise_for_status()
            bh_str = ((resp.json().get("result") or {}).get("value") or {}).get("blockhash")
            bh = Hash.from_string(bh_str) if bh_str else Hash.default()

        ix = transfer(
            TransferParams(
                from_pubkey=payer_pk,
                to_pubkey=to_pk,
                lamports=DEVNET_SOL_LAMPORTS_PRICE,
            )
        )
        msg = MessageV0.try_compile(payer_pk, [ix], [], bh)
        tx = VersionedTransaction.populate(msg, [Signature.default()])
        return UnsignedX402PaymentTx(
            payer=str(payer_pk),
            pay_to=str(to_pk),
            lamports=DEVNET_SOL_LAMPORTS_PRICE,
            sol_amount=DEVNET_SOL_LAMPORTS_PRICE / 1_000_000_000,
            cluster=self.cluster,
            transaction_base64=base64.b64encode(bytes(tx)).decode("ascii"),
        )

    async def verify_payment_header(
        self,
        payment_header: str,
    ) -> tuple[bool, X402PaymentReceipt | None, str]:
        """Strictly verifies an onchain Solana transaction proof from `X-PAYMENT`."""
        try:
            decoded = base64.b64decode(payment_header).decode("utf-8")
            proof: dict[str, Any] = json.loads(decoded)
        except Exception:
            try:
                proof = json.loads(payment_header)
            except Exception:
                return False, None, "Malformed X-PAYMENT header (expected base64 or JSON payload)."

        tx_sig = str(proof.get("tx_signature") or proof.get("signature") or "").strip()
        if not tx_sig or len(tx_sig) < 64:
            return False, None, "Invalid Solana transaction signature in X-PAYMENT."

        # Validate real Base58 Ed25519 Solana signature
        try:
            Signature.from_string(tx_sig)
        except Exception:
            return False, None, "Malformed Base58 Solana transaction signature."

        if tx_sig in self._used_signatures or (
            self._store is not None and self._store.is_x402_redeemed(tx_sig)
        ):
            return False, None, "Replay rejected: Solana transaction signature already redeemed."

        ok, receipt, reason = await self._verify_onchain_settlement(tx_sig)
        if not ok or receipt is None:
            return False, None, reason

        self._used_signatures.add(tx_sig)
        if self._store is not None:
            self._store.mark_x402_redeemed(tx_sig)
        return True, receipt, reason

    async def _fetch_transaction(self, tx_sig: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0)) as client:
            resp = await client.post(
                self.rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getTransaction",
                    "params": [
                        tx_sig,
                        {
                            "encoding": "jsonParsed",
                            "commitment": "confirmed",
                            "maxSupportedTransactionVersion": 0,
                        },
                    ],
                },
            )
            resp.raise_for_status()
            return resp.json().get("result")

    async def _verify_onchain_settlement(
        self, tx_sig: str
    ) -> tuple[bool, X402PaymentReceipt | None, str]:
        try:
            tx_result = await self._fetch_transaction(tx_sig)
        except Exception as exc:
            return False, None, f"Solana RPC verification failed: {exc}"

        if not tx_result:
            return False, None, "Transaction not yet confirmed on Solana RPC. Retry after confirmation."

        meta = tx_result.get("meta") or {}
        if meta.get("err") is not None:
            return False, None, f"Solana transaction failed onchain: {meta.get('err')}"

        # Freshness check (prevents replaying ancient historic Solana txs)
        block_time = tx_result.get("blockTime")
        if isinstance(block_time, int):
            age = int(time.time()) - block_time
            if age > MAX_TX_AGE_SECONDS:
                return (
                    False,
                    None,
                    f"Transaction too old ({age}s > {MAX_TX_AGE_SECONDS}s freshness window).",
                )

        # Extract account keys & actual payer
        msg = (tx_result.get("transaction") or {}).get("message") or {}
        raw_keys = msg.get("accountKeys") or []
        account_keys: list[str] = [
            k["pubkey"] if isinstance(k, dict) else str(k) for k in raw_keys
        ]
        actual_payer = account_keys[0] if account_keys else "unknown"
        slot = int(tx_result.get("slot") or 0)

        # 1. Check SPL USDC token transfer to self.receiver_wallet
        min_usdc_atomic = max(1, round(self.price_usdc * 1_000_000))
        usdc_received = self._compute_usdc_delta(meta, self.receiver_wallet, self.usdc_mint)
        if usdc_received >= min_usdc_atomic:
            settled_usdc = usdc_received / 1_000_000
            return (
                True,
                self._make_receipt(
                    mode="onchain_usdc_rpc",
                    tx_sig=tx_sig,
                    payer=actual_payer,
                    amount_settled=f"{settled_usdc:.4f} USDC",
                    slot=slot,
                ),
                "Verified real SPL USDC settlement onchain.",
            )

        # 2. On Devnet, also accept real native SOL transfer >= DEVNET_SOL_LAMPORTS_PRICE to receiver_wallet
        if self.cluster != "mainnet-beta":
            lamports_received = self._compute_lamports_delta(meta, account_keys, self.receiver_wallet)
            if lamports_received >= DEVNET_SOL_LAMPORTS_PRICE:
                settled_sol = lamports_received / 1_000_000_000
                return (
                    True,
                    self._make_receipt(
                        mode="onchain_sol_rpc",
                        tx_sig=tx_sig,
                        payer=actual_payer,
                        amount_settled=f"{settled_sol:.6f} SOL (Devnet)",
                        slot=slot,
                    ),
                    "Verified real Solana Devnet SOL settlement onchain.",
                )

        return (
            False,
            None,
            f"Transaction confirmed, but did not transfer required payment to {self.receiver_wallet}.",
        )

    @staticmethod
    def _compute_lamports_delta(
        meta: dict[str, Any], account_keys: list[str], receiver: str
    ) -> int:
        pre = meta.get("preBalances") or []
        post = meta.get("postBalances") or []
        for idx, key in enumerate(account_keys):
            if key == receiver and idx < len(pre) and idx < len(post):
                return int(post[idx]) - int(pre[idx])
        return 0

    @staticmethod
    def _compute_usdc_delta(meta: dict[str, Any], receiver: str, usdc_mint: str) -> int:
        def _sum_for(balances: list[dict[str, Any]]) -> int:
            total = 0
            for entry in balances:
                if entry.get("owner") == receiver and entry.get("mint") == usdc_mint:
                    amt = (entry.get("uiTokenAmount") or {}).get("amount", "0")
                    try:
                        total += int(amt)
                    except (TypeError, ValueError):
                        pass
            return total

        pre_sum = _sum_for(meta.get("preTokenBalances") or [])
        post_sum = _sum_for(meta.get("postTokenBalances") or [])
        return post_sum - pre_sum

    def _make_receipt(
        self,
        *,
        mode: str,
        tx_sig: str,
        payer: str,
        amount_settled: str,
        slot: int,
    ) -> X402PaymentReceipt:
        now = datetime.now(UTC)
        digest = hashlib.sha256(
            f"{tx_sig}:{payer}:{amount_settled}:{self.receiver_wallet}".encode()
        ).hexdigest()[:20]
        return X402PaymentReceipt(
            verified=True,
            mode=mode,
            tx_signature=tx_sig,
            payer=payer,
            pay_to=self.receiver_wallet,
            amount_settled=amount_settled,
            network=self.network_caip2,
            slot=slot,
            verified_at=now,
            receipt_hash=digest,
        )
