"""Pure Pydantic models for read-only Solana SPL Token & Token-2022 RPC security snapshots."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field


class Token2022ExtensionFinding(BaseModel):
    extension: str
    risk_level: str  # "CRITICAL" | "HIGH" | "MEDIUM" | "LOW"
    hard_block: bool = False
    summary: str
    state: dict[str, Any] = Field(default_factory=dict)


class SolanaTokenSecuritySnapshot(BaseModel):
    mint_address: str
    rpc_verified: bool = False
    rpc_error: str | None = None
    token_program_id: str | None = None
    token_standard: str = "unknown"  # "spl-token" | "token-2022" | "unknown"
    is_token_2022: bool = False
    is_initialized: bool | None = None
    decimals: int | None = None
    supply: str | None = None
    mint_authority: str | None = None
    freeze_authority: str | None = None
    mint_authority_status: str = "unknown"  # "active" | "revoked" | "unknown"
    freeze_authority_status: str = "unknown"  # "active" | "revoked" | "unknown"
    extensions: list[str] = Field(default_factory=list)
    risky_extensions: list[Token2022ExtensionFinding] = Field(default_factory=list)
    transfer_fee_bps: int | None = None
    permanent_delegate: str | None = None
    transfer_hook_program: str | None = None
    default_account_state: str | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    evidence_ref: str | None = None

