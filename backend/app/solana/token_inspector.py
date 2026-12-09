"""Direct Read-Only Solana RPC Inspector for SPL Token & Token-2022 Security Facts.

Reads live mint account state directly from Solana RPC (`getAccountInfo` with `jsonParsed`)
so TailGuard does not rely solely on third-party indexers for:
- Token program identity (`SPL Token` vs `Token-2022`)
- Active `mintAuthority` and `freezeAuthority`
- Dangerous Token-2022 extensions (`permanentDelegate`, `transferHook`, `defaultAccountState`,
  `transferFeeConfig`, `mintCloseAuthority`, `confidentialTransferMint`)

Read-only RPC call only: never signs or broadcasts transactions.
"""

from __future__ import annotations

import hashlib
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from app.coingecko.schemas import RawDataReceipt
from app.config import settings
from app.engine.onchain_models import SolanaTokenSecuritySnapshot, Token2022ExtensionFinding
from app.security import sanitize_error_message

SPL_TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"


def parse_token_2022_extensions(
    raw_extensions: list[dict[str, Any]],
) -> tuple[
    list[str],
    list[Token2022ExtensionFinding],
    int | None,
    str | None,
    str | None,
    str | None,
]:
    """Deterministically inspect parsed Solana Token-2022 extensions."""
    names: list[str] = []
    risky: list[Token2022ExtensionFinding] = []
    transfer_fee_bps: int | None = None
    permanent_delegate: str | None = None
    transfer_hook_program: str | None = None
    default_account_state: str | None = None

    for ext in raw_extensions:
        if not isinstance(ext, dict):
            continue
        ext_name = str(ext.get("extension") or "").strip()
        state = ext.get("state") if isinstance(ext.get("state"), dict) else {}
        if not ext_name:
            continue
        names.append(ext_name)

        if ext_name == "permanentDelegate":
            delegate = state.get("delegate")
            if delegate:
                permanent_delegate = str(delegate)
                risky.append(
                    Token2022ExtensionFinding(
                        extension=ext_name,
                        risk_level="CRITICAL",
                        hard_block=True,
                        summary=(
                            f"Token-2022 PermanentDelegate ({permanent_delegate}) can transfer or burn "
                            "tokens from any holder wallet without approval."
                        ),
                        state=state,
                    )
                )

        elif ext_name == "defaultAccountState":
            acct_state = str(state.get("accountState") or state.get("state") or "").strip().lower()
            default_account_state = acct_state or None
            if acct_state == "frozen":
                risky.append(
                    Token2022ExtensionFinding(
                        extension=ext_name,
                        risk_level="CRITICAL",
                        hard_block=True,
                        summary=(
                            "Token-2022 DefaultAccountState is frozen: newly created holder accounts "
                            "cannot transfer or sell until thawed by authority."
                        ),
                        state=state,
                    )
                )

        elif ext_name == "transferHook":
            hook_prog = state.get("programId") or state.get("program_id")
            if hook_prog:
                transfer_hook_program = str(hook_prog)
                risky.append(
                    Token2022ExtensionFinding(
                        extension=ext_name,
                        risk_level="HIGH",
                        hard_block=True,
                        summary=(
                            f"Token-2022 TransferHook invokes external program {transfer_hook_program} "
                            "on every transfer, which can block sells or impose custom restrictions."
                        ),
                        state=state,
                    )
                )

        elif ext_name == "transferFeeConfig":
            newer = state.get("newerTransferFee") if isinstance(state.get("newerTransferFee"), dict) else {}
            older = state.get("olderTransferFee") if isinstance(state.get("olderTransferFee"), dict) else {}
            raw_bps = newer.get("transferFeeBasisPoints", older.get("transferFeeBasisPoints"))
            try:
                bps = int(raw_bps) if raw_bps is not None else 0
            except (TypeError, ValueError):
                bps = 0
            transfer_fee_bps = bps
            if bps >= 500:
                risky.append(
                    Token2022ExtensionFinding(
                        extension=ext_name,
                        risk_level="HIGH",
                        hard_block=bps >= 1000,
                        summary=(
                            f"Token-2022 TransferFeeConfig charges {bps / 100:.2f}% ({bps} bps) "
                            "per transfer."
                        ),
                        state=state,
                    )
                )
            elif bps > 0:
                risky.append(
                    Token2022ExtensionFinding(
                        extension=ext_name,
                        risk_level="MEDIUM",
                        hard_block=False,
                        summary=(
                            f"Token-2022 TransferFeeConfig charges {bps / 100:.2f}% ({bps} bps) "
                            "transfer fee."
                        ),
                        state=state,
                    )
                )

        elif ext_name == "mintCloseAuthority":
            close_auth = state.get("closeAuthority") or state.get("close_authority")
            if close_auth:
                risky.append(
                    Token2022ExtensionFinding(
                        extension=ext_name,
                        risk_level="MEDIUM",
                        hard_block=False,
                        summary=(
                            f"Token-2022 MintCloseAuthority ({close_auth}) is enabled on this mint."
                        ),
                        state=state,
                    )
                )

        elif ext_name == "confidentialTransferMint":
            risky.append(
                Token2022ExtensionFinding(
                    extension=ext_name,
                    risk_level="MEDIUM",
                    hard_block=False,
                    summary="Token-2022 ConfidentialTransferMint is enabled, limiting transfer transparency.",
                    state=state,
                )
            )

    return (
        names,
        risky,
        transfer_fee_bps,
        permanent_delegate,
        transfer_hook_program,
        default_account_state,
    )


class SolanaTokenInspector:
    """Fetches read-only on-chain SPL Token & Token-2022 mint metadata directly from Solana RPC."""

    def __init__(self, rpc_url: str | None = None, timeout_seconds: float = 8.0) -> None:
        self.rpc_url = (rpc_url or settings.solana_mainnet_rpc_url).strip()
        self._timeout = httpx.Timeout(timeout_seconds)
        self._cache: dict[str, tuple[SolanaTokenSecuritySnapshot, RawDataReceipt, float]] = {}

    async def inspect_mint(
        self, mint_address: str, *, ttl: float = 45.0
    ) -> tuple[SolanaTokenSecuritySnapshot, RawDataReceipt | None]:
        now_mono = time.monotonic()
        cached = self._cache.get(mint_address)
        if cached and cached[2] > now_mono:
            return cached[0], cached[1]

        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    self.rpc_url,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "getAccountInfo",
                        "params": [mint_address, {"encoding": "jsonParsed", "commitment": "confirmed"}],
                    },
                )
                ms = (time.perf_counter() - t0) * 1000
                resp.raise_for_status()
                body = resp.json()
                digest = hashlib.sha256(resp.content).hexdigest()[:16]
        except Exception as exc:
            return (
                SolanaTokenSecuritySnapshot(
                    mint_address=mint_address,
                    rpc_verified=False,
                    rpc_error=sanitize_error_message(exc),
                    fetched_at=datetime.now(UTC),
                ),
                None,
            )

        now_utc = datetime.now(UTC)
        receipt = RawDataReceipt(
            endpoint="solana-rpc:getAccountInfo(mint)",
            fetched_at=now_utc,
            sha256_prefix=digest,
            status_code=200,
            latency_ms=round(ms, 1),
        )

        if body.get("error"):
            return (
                SolanaTokenSecuritySnapshot(
                    mint_address=mint_address,
                    rpc_verified=False,
                    rpc_error=sanitize_error_message(str(body.get("error"))),
                    fetched_at=now_utc,
                    evidence_ref=f"sha256:{digest}",
                ),
                receipt,
            )

        val = (body.get("result") or {}).get("value")
        if not val:
            return (
                SolanaTokenSecuritySnapshot(
                    mint_address=mint_address,
                    rpc_verified=False,
                    rpc_error="Mint account not found on Solana RPC.",
                    fetched_at=now_utc,
                    evidence_ref=f"sha256:{digest}",
                ),
                receipt,
            )

        owner_program = str(val.get("owner") or "")
        data_obj = val.get("data") if isinstance(val.get("data"), dict) else {}
        parsed = data_obj.get("parsed") if isinstance(data_obj.get("parsed"), dict) else {}
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}

        is_t22 = owner_program == TOKEN_2022_PROGRAM_ID
        if owner_program == SPL_TOKEN_PROGRAM_ID:
            standard = "spl-token"
        elif is_t22:
            standard = "token-2022"
        else:
            standard = "unknown"

        mint_auth = info.get("mintAuthority")
        freeze_auth = info.get("freezeAuthority")
        has_parsed_mint = parsed.get("type") == "mint" or "decimals" in info

        mint_status = (
            "unknown"
            if not has_parsed_mint
            else ("active" if mint_auth else "revoked")
        )
        freeze_status = (
            "unknown"
            if not has_parsed_mint
            else ("active" if freeze_auth else "revoked")
        )

        raw_exts = info.get("extensions") if isinstance(info.get("extensions"), list) else []
        (
            ext_names,
            risky_exts,
            fee_bps,
            perm_delegate,
            hook_prog,
            def_state,
        ) = parse_token_2022_extensions(raw_exts)

        snapshot = SolanaTokenSecuritySnapshot(
            mint_address=mint_address,
            rpc_verified=has_parsed_mint,
            token_program_id=owner_program or None,
            token_standard=standard,
            is_token_2022=is_t22,
            is_initialized=info.get("isInitialized") if isinstance(info.get("isInitialized"), bool) else None,
            decimals=int(info["decimals"]) if isinstance(info.get("decimals"), int) else None,
            supply=str(info["supply"]) if info.get("supply") is not None else None,
            mint_authority=str(mint_auth) if mint_auth else None,
            freeze_authority=str(freeze_auth) if freeze_auth else None,
            mint_authority_status=mint_status,
            freeze_authority_status=freeze_status,
            extensions=ext_names,
            risky_extensions=risky_exts,
            transfer_fee_bps=fee_bps,
            permanent_delegate=perm_delegate,
            transfer_hook_program=hook_prog,
            default_account_state=def_state,
            fetched_at=now_utc,
            evidence_ref=f"sha256:{digest}",
        )
        self._cache[mint_address] = (snapshot, receipt, now_mono + ttl)
        return snapshot, receipt
