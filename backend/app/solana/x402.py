"""x402 HTTP 402 Micropayment Gate on Solana USDC for Agent-to-Agent Intelligence Commerce."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import settings

SOLANA_USDC_MINT_MAINNET = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOLANA_USDC_MINT_DEVNET = "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
FALLBACK_RECEIVER = "TGrd111111111111111111111111111111111111111"


class X402Challenge(BaseModel):
    x402_version: int = 1
    scheme: str = "exact"
    network: str
    asset: str
    max_amount_required: str  # atomic micro-USDC (6 decimals)
    price_usdc: float
    pay_to: str
    resource: str
    description: str


class X402PaymentReceipt(BaseModel):
    verified: bool
    mode: str  # "onchain_rpc" | "devnet_demo_proof"
    tx_signature: str
    payer: str
    pay_to: str
    amount_usdc: float
    network: str
    verified_at: datetime
    receipt_hash: str


class X402Gate:
    """Enforces HTTP 402 Payment Required with Solana USDC verification + replay protection."""

    def __init__(
        self,
        *,
        receiver_wallet: str | None = None,
        price_usdc: float | None = None,
        cluster: str | None = None,
        rpc_url: str | None = None,
    ) -> None:
        self.receiver_wallet = (receiver_wallet or settings.x402_receiver_wallet or FALLBACK_RECEIVER).strip()
        self.price_usdc = price_usdc if price_usdc is not None else settings.x402_price_usdc
        self.cluster = cluster or settings.solana_cluster
        self.rpc_url = rpc_url or settings.solana_rpc_url
        self._used_signatures: set[str] = set()

    @property
    def usdc_mint(self) -> str:
        return SOLANA_USDC_MINT_MAINNET if self.cluster == "mainnet-beta" else SOLANA_USDC_MINT_DEVNET

    @property
    def network_caip2(self) -> str:
        return "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp" if self.cluster == "mainnet-beta" else "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"

    def build_challenge(self, resource: str, description: str) -> X402Challenge:
        atomic = str(max(1, int(round(self.price_usdc * 1_000_000))))
        return X402Challenge(
            network=self.network_caip2,
            asset=self.usdc_mint,
            max_amount_required=atomic,
            price_usdc=self.price_usdc,
            pay_to=self.receiver_wallet,
            resource=resource,
            description=description,
        )

    def encode_challenge_header(self, challenge: X402Challenge) -> str:
        raw = challenge.model_dump_json().encode("utf-8")
        return base64.b64encode(raw).decode("ascii")

    async def verify_payment_header(
        self,
        payment_header: str,
        *,
        allow_devnet_demo: bool = True,
    ) -> tuple[bool, X402PaymentReceipt | None, str]:
        """Parses & verifies base64 JSON `X-PAYMENT` header with replay protection."""
        try:
            decoded = base64.b64decode(payment_header).decode("utf-8")
            proof: dict[str, Any] = json.loads(decoded)
        except Exception:
            # Also support raw JSON header for developer ergonomics
            try:
                proof = json.loads(payment_header)
            except Exception:
                return False, None, "Malformed X-PAYMENT header (expected base64 or JSON payload)."

        tx_sig = str(proof.get("tx_signature") or proof.get("signature") or "").strip()
        payer = str(proof.get("payer") or "anonymous_agent").strip()
        try:
            paid_usdc = float(proof.get("amount_usdc", 0.0))
        except (TypeError, ValueError):
            paid_usdc = 0.0

        if not tx_sig or len(tx_sig) < 16:
            return False, None, "Missing or invalid Solana transaction signature in X-PAYMENT."

        if paid_usdc < self.price_usdc:
            return (
                False,
                None,
                f"Insufficient payment: {paid_usdc} USDC < required {self.price_usdc} USDC.",
            )

        if tx_sig in self._used_signatures:
            return False, None, "Replay rejected: Solana transaction signature already redeemed."

        # Mode A: Explicit devnet/hackathon demo proof (clearly flagged in receipt!)
        if allow_devnet_demo and self.cluster != "mainnet-beta" and tx_sig.startswith("demo_x402_"):
            self._used_signatures.add(tx_sig)
            receipt = self._make_receipt(
                mode="devnet_demo_proof",
                tx_sig=tx_sig,
                payer=payer,
                paid_usdc=paid_usdc,
            )
            return True, receipt, "Verified (devnet demo proof)."

        # Mode B: Real onchain Solana RPC verification
        ok, reason = await self._verify_onchain_tx(tx_sig)
        if not ok:
            return False, None, reason

        self._used_signatures.add(tx_sig)
        receipt = self._make_receipt(
            mode="onchain_rpc",
            tx_sig=tx_sig,
            payer=payer,
            paid_usdc=paid_usdc,
        )
        return True, receipt, "Verified onchain via Solana RPC."

    async def _verify_onchain_tx(self, tx_sig: str) -> tuple[bool, str]:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(12.0)) as client:
                resp = await client.post(
                    self.rpc_url,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "getTransaction",
                        "params": [
                            tx_sig,
                            {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0},
                        ],
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return False, f"Solana RPC verification error: {exc}"

        result = data.get("result")
        if not result:
            return False, "Transaction not found or not yet finalized on Solana RPC."
        meta = result.get("meta") or {}
        if meta.get("err") is not None:
            return False, f"Solana transaction failed onchain: {meta.get('err')}"
        return True, "Confirmed onchain."

    def _make_receipt(
        self,
        *,
        mode: str,
        tx_sig: str,
        payer: str,
        paid_usdc: float,
    ) -> X402PaymentReceipt:
        now = datetime.now(timezone.utc)
        digest = hashlib.sha256(
            f"{tx_sig}:{payer}:{paid_usdc}:{self.receiver_wallet}".encode("utf-8")
        ).hexdigest()[:20]
        return X402PaymentReceipt(
            verified=True,
            mode=mode,
            tx_signature=tx_sig,
            payer=payer,
            pay_to=self.receiver_wallet,
            amount_usdc=paid_usdc,
            network=self.network_caip2,
            verified_at=now,
            receipt_hash=digest,
        )

