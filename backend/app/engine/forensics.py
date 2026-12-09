"""Deterministic Long-Tail Forensics Engine powered by CoinGecko Analyst+ data."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.coingecko.schemas import (
    OHLCVCandle,
    PoolSnapshot,
    RawDataReceipt,
    TokenHolder,
    TokenInfoSnapshot,
    TopTraderSnapshot,
    TradeRecord,
)
from app.engine.onchain_models import SolanaTokenSecuritySnapshot


class RiskTier(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Verdict(StrEnum):
    ALLOW = "ALLOW"
    CAUTION = "CAUTION"
    BLOCK = "BLOCK"
    UNKNOWN = "UNKNOWN"


class FindingCategory(StrEnum):
    """Strict 3-category separation: never convert UNKNOWN into SAFE."""

    OBSERVED_RISK = "OBSERVED_RISK"
    WARNING = "WARNING"
    UNKNOWN = "UNKNOWN"


MAX_ALLOWED_SLIPPAGE_BPS = 500  # 5.0% hard policy ceiling (single source of truth)


class PolicyThresholds(BaseModel):
    """Hard deterministic risk policy mirroring the Solana Anchor PolicyGuard PDA."""

    min_liquidity_usd: float = 50_000.0
    max_top10_non_lp_pct: float = 35.0
    max_single_non_lp_holder_pct: float = 15.0
    max_anomalous_trade_pct: float = 10.0
    max_zero_cost_dump_usd: float = 25_000.0
    min_holder_count: int = 100
    min_gt_score: float = 40.0
    max_1m_volatility_pct: float = 25.0
    max_trade_size_usd: float = 500.0
    daily_spend_cap_usd: float = 2_000.0
    max_slippage_bps: int = Field(default=MAX_ALLOWED_SLIPPAGE_BPS, ge=10, le=MAX_ALLOWED_SLIPPAGE_BPS)
    max_data_age_seconds: int = 300
    kill_switch_active: bool = False


class RiskFlag(BaseModel):
    code: str
    category: FindingCategory = FindingCategory.WARNING
    severity: RiskTier
    title: str
    detail: str
    scope_note: str | None = None
    penalty: int = 0
    hard_block: bool = False
    observed_value: Any = None
    threshold_value: Any = None
    data_source: str = "CoinGecko Analyst API"
    observed_at: datetime | None = None
    evidence_ref: str | None = None


class StructuredRiskAssessment(BaseModel):
    """Separated deterministic risk dimensions (never conflates severity, coverage, confidence, freshness)."""

    verdict: str  # "ALLOW" | "WARN" | "BLOCK" | "UNKNOWN"
    severity: RiskTier
    evidence_coverage: float = Field(ge=0.0, le=1.0)
    confidence: str  # "LOW" | "MEDIUM" | "HIGH"
    data_freshness: str  # "FRESH" | "STALE" | "UNKNOWN"
    observed_risk_count: int = 0
    warning_count: int = 0
    unknown_count: int = 0
    contradiction_detected: bool = False
    onchain_rpc_verified: bool = False


class InsiderDumper(BaseModel):
    wallet_address: str
    total_buy_count: int
    total_buy_usd: float
    total_sell_count: int
    total_sell_usd: float
    realized_pnl_usd: float
    explorer_url: str | None = None


class ForensicMetrics(BaseModel):
    price_usd: float = 0.0
    fdv_usd: float = 0.0
    market_cap_usd: float | None = None
    liquidity_usd: float = 0.0
    volume_m5_usd: float = 0.0
    volume_h1_usd: float = 0.0
    volume_h24_usd: float = 0.0
    volume_to_liquidity_24h: float = 0.0
    volume_acceleration_ratio: float | None = None
    price_change_h1_pct: float = 0.0
    price_change_h24_pct: float = 0.0
    buys_h1: int = 0
    sells_h1: int = 0
    holder_count: int = 0
    top_10_holder_pct: float = 0.0
    non_lp_top_10_pct: float = 0.0
    largest_non_lp_holder_pct: float = 0.0
    gt_score: float = 0.0
    anomalous_trade_count: int = 0
    anomalous_trade_pct: float = 0.0
    buy_sell_ratio_h1: float = 0.0
    zero_cost_dumper_count: int = 0
    zero_cost_dump_total_usd: float = 0.0
    smart_money_realized_pnl_usd: float = 0.0
    ohlcv_1m_volatility_pct: float = 0.0
    holders_7d_delta_pct: float | None = None
    pool_created_at: str | None = None
    pool_age_hours: float | None = None


class HolderPoint(BaseModel):
    date: str
    count: int


class ForensicDossier(BaseModel):
    """Immutable deterministic forensic verdict grounded in raw CoinGecko Analyst data."""

    token_address: str
    pool_address: str
    symbol: str
    name: str
    decimals: int = 6
    image_url: str | None = None
    dex: str
    pair_name: str
    pool_source_endpoint: str = ""
    generated_at: datetime
    data_oldest_fetched_at: datetime | None = None
    freshness_status: str = "fresh"  # "fresh" | "stale" | "unknown"
    safety_score: int = Field(ge=0, le=100)
    risk_tier: RiskTier
    verdict: Verdict
    hard_block_reasons: list[str] = Field(default_factory=list)
    flags: list[RiskFlag] = Field(default_factory=list)
    insider_dumpers: list[InsiderDumper] = Field(default_factory=list)
    top_traders_sampled: int = 0
    metrics: ForensicMetrics
    ohlcv_1m: list[OHLCVCandle] = Field(default_factory=list)
    holders_7d: list[HolderPoint] = Field(default_factory=list)
    mint_authority_active: bool = False
    freeze_authority_active: bool = False
    mint_authority_status: str = "revoked"  # "active" | "revoked" | "unknown"
    freeze_authority_status: str = "revoked"  # "active" | "revoked" | "unknown"
    is_honeypot: str | bool = "unknown"
    launchpad_graduated: bool | None = None
    data_missing_sources: list[str] = Field(default_factory=list)
    data_stale_sources: list[str] = Field(default_factory=list)
    data_fresh_sources: list[str] = Field(default_factory=list)
    data_freshness_seconds: float | None = None
    clock_skew_detected: bool = False
    scoring_methodology_note: str = (
        "Rule-based deterministic score starting at 100 minus explicit penalties. "
        "Passing these checks does not prove a token is risk-free."
    )
    receipts: list[RawDataReceipt] = Field(default_factory=list)
    onchain_security: SolanaTokenSecuritySnapshot | None = None
    assessment: StructuredRiskAssessment | None = None
    dossier_hash: str = ""


WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112"


class ForensicsEngine:
    """Computes deterministic, auditable safety verdicts without any LLM involvement."""

    def __init__(self, policy: PolicyThresholds | None = None) -> None:
        self.policy = policy or PolicyThresholds()

    def evaluate(
        self,
        *,
        pool: PoolSnapshot,
        token_info: TokenInfoSnapshot,
        top_holders: list[TokenHolder],
        top_traders: list[TopTraderSnapshot],
        recent_trades: list[TradeRecord],
        ohlcv_1m: list[OHLCVCandle],
        holders_chart: list[tuple[str, int]] | None = None,
        receipts: list[RawDataReceipt] | None = None,
        missing_sources: list[str] | None = None,
        policy_override: PolicyThresholds | None = None,
        onchain_security: SolanaTokenSecuritySnapshot | None = None,
        now: datetime | None = None,
    ) -> ForensicDossier:
        policy = policy_override or self.policy
        eval_now = now or datetime.now(UTC)
        score = 100
        flags: list[RiskFlag] = []
        hard_blocks: list[str] = []
        missing_list = list(dict.fromkeys(missing_sources or []))
        missing_set = set(missing_list)
        stale_sources: list[str] = []
        fresh_sources: list[str] = []
        max_age_seconds: float | None = None
        oldest_fetched_at: datetime | None = None
        clock_skew_detected = False
        freshness_status = "fresh"

        # 0. Emergency Kill Switch
        if policy.kill_switch_active:
            flags.append(
                RiskFlag(
                    code="KILL_SWITCH_ACTIVE",
                    severity=RiskTier.CRITICAL,
                    title="Emergency Policy Kill-Switch Active",
                    detail="Onchain/local kill-switch is engaged. All trade executions are blocked.",
                    penalty=100,
                    hard_block=True,
                )
            )
            hard_blocks.append("KILL_SWITCH_ACTIVE")

        # 0b. Data Availability & Freshness Verification (unknown/stale != passed)
        if "token_info" in missing_set:
            flags.append(
                RiskFlag(
                    code="DATA_UNAVAILABLE_SECURITY",
                    severity=RiskTier.CRITICAL,
                    title="Token Security Metadata Unavailable",
                    detail=(
                        "CoinGecko /tokens/{address}/info failed or timed out. "
                        "Authority and holder security cannot be verified and is not treated as passed."
                    ),
                    penalty=35,
                    hard_block=True,
                    observed_value="unavailable",
                    threshold_value="required",
                )
            )
            hard_blocks.append("DATA_UNAVAILABLE_SECURITY")
            score -= 35

        missing_critical_forensics = [s for s in ("top_holders", "top_traders") if s in missing_set]
        if missing_critical_forensics:
            both_missing = len(missing_critical_forensics) >= 2
            penalty = 30 if both_missing else 18
            flags.append(
                RiskFlag(
                    code="DATA_UNAVAILABLE_FORENSICS",
                    severity=RiskTier.CRITICAL if both_missing else RiskTier.HIGH,
                    title="Onchain Holder or Trader Forensics Unavailable",
                    detail=(
                        f"Missing CoinGecko dataset(s): {', '.join(missing_critical_forensics)}. "
                        "Unavailable metrics are marked unknown and not treated as passed."
                    ),
                    penalty=penalty,
                    hard_block=both_missing,
                    observed_value=missing_critical_forensics,
                    threshold_value="available",
                )
            )
            if both_missing:
                hard_blocks.append("DATA_UNAVAILABLE_FORENSICS")
            score -= penalty

        missing_optional = [
            s for s in ("recent_trades", "ohlcv_1m", "holders_chart") if s in missing_set
        ]
        if missing_optional:
            flags.append(
                RiskFlag(
                    code="PARTIAL_DATA_UNAVAILABLE",
                    severity=RiskTier.MEDIUM,
                    title="Supplemental Market Telemetry Unavailable",
                    detail=(
                        f"Optional CoinGecko dataset(s) unavailable: {', '.join(missing_optional)}. "
                        "Checks depending on these feeds are reported as unknown."
                    ),
                    penalty=6,
                    observed_value=missing_optional,
                )
            )
            score -= 6

        if receipts is not None and len(receipts) == 0:
            freshness_status = "unknown"
            flags.append(
                RiskFlag(
                    code="DATA_FRESHNESS_UNKNOWN",
                    severity=RiskTier.HIGH,
                    title="Market Data Freshness Unknown",
                    detail=(
                        "No CoinGecko data receipt timestamps were available for this audit. "
                        "Unknown freshness is not treated as fresh."
                    ),
                    penalty=18,
                    observed_value="unknown",
                    threshold_value=f"<= {policy.max_data_age_seconds}s",
                )
            )
            score -= 18

        for rcpt in receipts or []:
            fetched = rcpt.fetched_at
            if fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=UTC)
            else:
                fetched = fetched.astimezone(UTC)
            if oldest_fetched_at is None or fetched < oldest_fetched_at:
                oldest_fetched_at = fetched
            raw_age_s = (eval_now - fetched).total_seconds()
            if raw_age_s < -30.0:
                # Severe future clock skew invalidates freshness measurement
                clock_skew_detected = True
                continue
            if raw_age_s < -5.0:
                clock_skew_detected = True
            age_s = max(0.0, raw_age_s)
            if max_age_seconds is None or age_s > max_age_seconds:
                max_age_seconds = round(age_s, 1)
            if age_s > policy.max_data_age_seconds:
                stale_sources.append(rcpt.endpoint)
            else:
                fresh_sources.append(rcpt.endpoint)

        if clock_skew_detected and max_age_seconds is None:
            freshness_status = "unknown"
            flags.append(
                RiskFlag(
                    code="DATA_FRESHNESS_UNKNOWN",
                    severity=RiskTier.HIGH,
                    title="Market Data Freshness Unknown (Clock Skew)",
                    detail=(
                        "CoinGecko receipt timestamps appear ahead of server UTC clock (>30s skew). "
                        "Freshness cannot be verified and is not treated as fresh."
                    ),
                    penalty=18,
                    observed_value="clock_skew",
                    threshold_value=f"<= {policy.max_data_age_seconds}s",
                )
            )
            score -= 18

        if stale_sources:
            freshness_status = "stale"
            severely_stale = (max_age_seconds or 0.0) > (policy.max_data_age_seconds * 3)
            penalty = 30 if severely_stale else 16
            flags.append(
                RiskFlag(
                    code="STALE_MARKET_DATA",
                    severity=RiskTier.CRITICAL if severely_stale else RiskTier.HIGH,
                    title="Stale CoinGecko Market Data",
                    detail=(
                        f"{len(stale_sources)} CoinGecko receipt(s) are {max_age_seconds:.0f}s old "
                        f"({len(fresh_sources)} fresh; policy freshness limit {policy.max_data_age_seconds}s)."
                    ),
                    penalty=penalty,
                    hard_block=severely_stale,
                    observed_value=max_age_seconds,
                    threshold_value=policy.max_data_age_seconds,
                )
            )
            if severely_stale:
                hard_blocks.append("STALE_MARKET_DATA")
            score -= penalty

        # 1. Mint / Freeze Authority, Solana RPC Cross-Check, Token-2022 Extensions & Honeypot Checks
        cg_mint_status = self._authority_status(
            token_info.mint_authority, source_missing=("token_info" in missing_set)
        )
        cg_freeze_status = self._authority_status(
            token_info.freeze_authority, source_missing=("token_info" in missing_set)
        )
        mint_status = cg_mint_status
        freeze_status = cg_freeze_status
        mint_value: Any = token_info.mint_authority
        freeze_value: Any = token_info.freeze_authority
        contradiction_detected = False

        if onchain_security is not None:
            if onchain_security.rpc_verified:
                rpc_mint = onchain_security.mint_authority_status
                rpc_freeze = onchain_security.freeze_authority_status

                # Cross-check CoinGecko vs direct Solana RPC mint authority
                if rpc_mint == "active":
                    if cg_mint_status == "revoked":
                        contradiction_detected = True
                        flags.append(
                            RiskFlag(
                                code="SOURCE_CONTRADICTION_AUTHORITY",
                                category=FindingCategory.OBSERVED_RISK,
                                severity=RiskTier.CRITICAL,
                                title="Contradictory Mint Authority Between CoinGecko and Solana RPC",
                                detail=(
                                    f"Solana RPC confirms active mintAuthority ({onchain_security.mint_authority}) "
                                    "while CoinGecko reported revoked/none. Direct on-chain state takes precedence."
                                ),
                                penalty=25,
                                hard_block=True,
                                observed_value={
                                    "solana_rpc": onchain_security.mint_authority,
                                    "coingecko": token_info.mint_authority,
                                },
                                threshold_value="revoked across all sources",
                                data_source="Solana RPC (getAccountInfo) vs CoinGecko /tokens/{addr}/info",
                                observed_at=onchain_security.fetched_at,
                                evidence_ref=onchain_security.evidence_ref,
                            )
                        )
                        hard_blocks.append("SOURCE_CONTRADICTION_AUTHORITY")
                        score -= 25
                    mint_status = "active"
                    mint_value = onchain_security.mint_authority
                elif rpc_mint == "revoked" and cg_mint_status == "active":
                    contradiction_detected = True
                    flags.append(
                        RiskFlag(
                            code="SOURCE_CONTRADICTION_AUTHORITY",
                            category=FindingCategory.UNKNOWN,
                            severity=RiskTier.HIGH,
                            title="Contradictory Mint Authority Reported Across Sources",
                            detail=(
                                f"CoinGecko reports mint_authority={token_info.mint_authority} while "
                                "Solana RPC reports mintAuthority=null. Contradictory source data is flagged for review."
                            ),
                            penalty=15,
                            hard_block=False,
                            observed_value={
                                "solana_rpc": "revoked",
                                "coingecko": token_info.mint_authority,
                            },
                            threshold_value="consistent across sources",
                            data_source="Solana RPC (getAccountInfo) vs CoinGecko /tokens/{addr}/info",
                            observed_at=onchain_security.fetched_at,
                            evidence_ref=onchain_security.evidence_ref,
                        )
                    )
                    mint_status = "unknown"
                    score -= 15
                elif rpc_mint == "revoked" and cg_mint_status == "unknown":
                    mint_status = "revoked"

                # Cross-check CoinGecko vs direct Solana RPC freeze authority
                if rpc_freeze == "active":
                    if cg_freeze_status == "revoked":
                        contradiction_detected = True
                        flags.append(
                            RiskFlag(
                                code="SOURCE_CONTRADICTION_AUTHORITY",
                                category=FindingCategory.OBSERVED_RISK,
                                severity=RiskTier.CRITICAL,
                                title="Contradictory Freeze Authority Between CoinGecko and Solana RPC",
                                detail=(
                                    f"Solana RPC confirms active freezeAuthority ({onchain_security.freeze_authority}) "
                                    "while CoinGecko reported revoked/none. Direct on-chain state takes precedence."
                                ),
                                penalty=25,
                                hard_block=True,
                                observed_value={
                                    "solana_rpc": onchain_security.freeze_authority,
                                    "coingecko": token_info.freeze_authority,
                                },
                                threshold_value="revoked across all sources",
                                data_source="Solana RPC (getAccountInfo) vs CoinGecko /tokens/{addr}/info",
                                observed_at=onchain_security.fetched_at,
                                evidence_ref=onchain_security.evidence_ref,
                            )
                        )
                        if "SOURCE_CONTRADICTION_AUTHORITY" not in hard_blocks:
                            hard_blocks.append("SOURCE_CONTRADICTION_AUTHORITY")
                        score -= 25
                    freeze_status = "active"
                    freeze_value = onchain_security.freeze_authority
                elif rpc_freeze == "revoked" and cg_freeze_status == "active":
                    contradiction_detected = True
                    flags.append(
                        RiskFlag(
                            code="SOURCE_CONTRADICTION_AUTHORITY",
                            category=FindingCategory.UNKNOWN,
                            severity=RiskTier.HIGH,
                            title="Contradictory Freeze Authority Reported Across Sources",
                            detail=(
                                f"CoinGecko reports freeze_authority={token_info.freeze_authority} while "
                                "Solana RPC reports freezeAuthority=null. Contradictory source data is flagged for review."
                            ),
                            penalty=15,
                            hard_block=False,
                            observed_value={
                                "solana_rpc": "revoked",
                                "coingecko": token_info.freeze_authority,
                            },
                            threshold_value="consistent across sources",
                            data_source="Solana RPC (getAccountInfo) vs CoinGecko /tokens/{addr}/info",
                            observed_at=onchain_security.fetched_at,
                            evidence_ref=onchain_security.evidence_ref,
                        )
                    )
                    freeze_status = "unknown"
                    score -= 15
                elif rpc_freeze == "revoked" and cg_freeze_status == "unknown":
                    freeze_status = "revoked"

                # Token-2022 Extensions Risk Checks (verified directly on-chain)
                ext_code_map = {
                    "permanentDelegate": ("TOKEN_2022_PERMANENT_DELEGATE", "Token-2022 Permanent Delegate Active", 40),
                    "defaultAccountState": ("TOKEN_2022_DEFAULT_FROZEN", "Token-2022 Default Account State Frozen", 40),
                    "transferHook": ("TOKEN_2022_TRANSFER_HOOK", "Token-2022 Transfer Hook Program Active", 30),
                    "transferFeeConfig": ("TOKEN_2022_TRANSFER_FEE", "Token-2022 Transfer Fee Configured", 16),
                    "mintCloseAuthority": ("TOKEN_2022_MINT_CLOSE_AUTHORITY", "Token-2022 Mint Close Authority Enabled", 10),
                    "confidentialTransferMint": ("TOKEN_2022_CONFIDENTIAL_TRANSFER", "Token-2022 Confidential Transfers Enabled", 8),
                }
                for ext_finding in onchain_security.risky_extensions:
                    code, title, ext_pen = ext_code_map.get(
                        ext_finding.extension,
                        (f"TOKEN_2022_{ext_finding.extension.upper()}", f"Token-2022 Extension: {ext_finding.extension}", 12),
                    )
                    sev = RiskTier(ext_finding.risk_level) if ext_finding.risk_level in RiskTier._value2member_map_ else RiskTier.MEDIUM
                    cat = (
                        FindingCategory.OBSERVED_RISK
                        if (ext_finding.hard_block or sev in (RiskTier.CRITICAL, RiskTier.HIGH))
                        else FindingCategory.WARNING
                    )
                    flags.append(
                        RiskFlag(
                            code=code,
                            category=cat,
                            severity=sev,
                            title=title,
                            detail=ext_finding.summary,
                            penalty=ext_pen,
                            hard_block=ext_finding.hard_block,
                            observed_value=ext_finding.state or ext_finding.extension,
                            threshold_value="no high-risk Token-2022 extensions",
                            data_source="Solana RPC (getAccountInfo / Token-2022)",
                            observed_at=onchain_security.fetched_at,
                            evidence_ref=onchain_security.evidence_ref,
                        )
                    )
                    if ext_finding.hard_block and code not in hard_blocks:
                        hard_blocks.append(code)
                    score -= ext_pen
            else:
                flags.append(
                    RiskFlag(
                        code="ONCHAIN_RPC_UNAVAILABLE",
                        category=FindingCategory.UNKNOWN,
                        severity=RiskTier.MEDIUM,
                        title="Direct Solana RPC Mint Verification Unavailable",
                        detail=(
                            f"Could not verify SPL/Token-2022 mint state directly via Solana RPC "
                            f"({onchain_security.rpc_error or 'unavailable'}). Token-2022 extensions are unknown."
                        ),
                        penalty=8,
                        hard_block=False,
                        observed_value=onchain_security.rpc_error or "unavailable",
                        threshold_value="verified via Solana RPC",
                        data_source="Solana RPC (getAccountInfo)",
                        observed_at=onchain_security.fetched_at,
                        evidence_ref=onchain_security.evidence_ref,
                    )
                )
                score -= 8

        mint_active = mint_status == "active"
        freeze_active = freeze_status == "active"
        honeypot_flagged = str(token_info.is_honeypot).lower() in ("true", "yes", "1")

        if "token_info" not in missing_set and (
            mint_status == "unknown" or freeze_status == "unknown"
        ):
            flags.append(
                RiskFlag(
                    code="AUTHORITY_STATUS_UNKNOWN",
                    category=FindingCategory.UNKNOWN,
                    severity=RiskTier.MEDIUM,
                    title="Token Authority Status Unknown",
                    detail=(
                        f"Mint authority={mint_status}, freeze authority={freeze_status}. "
                        "Unknown authority values are not treated as verified revoked."
                    ),
                    penalty=8,
                    observed_value={"mint": mint_status, "freeze": freeze_status},
                )
            )
            score -= 8

        if honeypot_flagged:
            flags.append(
                RiskFlag(
                    code="HONEYPOT_DETECTED",
                    category=FindingCategory.OBSERVED_RISK,
                    severity=RiskTier.CRITICAL,
                    title="Honeypot Flagged by CoinGecko Onchain Security",
                    detail="Token is marked as honeypot: sell transactions may fail.",
                    penalty=60,
                    hard_block=True,
                    observed_value=token_info.is_honeypot,
                )
            )
            hard_blocks.append("HONEYPOT_DETECTED")
            score -= 60

        if mint_active:
            flags.append(
                RiskFlag(
                    code="MINT_AUTHORITY_ACTIVE",
                    category=FindingCategory.OBSERVED_RISK,
                    severity=RiskTier.CRITICAL,
                    title="Mint Authority Not Revoked",
                    detail=f"Creator can mint unlimited supply ({mint_value}).",
                    penalty=30,
                    hard_block=True,
                    observed_value=mint_value,
                    threshold_value="revoked",
                )
            )
            hard_blocks.append("MINT_AUTHORITY_ACTIVE")
            score -= 30

        if freeze_active:
            flags.append(
                RiskFlag(
                    code="FREEZE_AUTHORITY_ACTIVE",
                    category=FindingCategory.OBSERVED_RISK,
                    severity=RiskTier.CRITICAL,
                    title="Freeze Authority Not Revoked",
                    detail=f"Creator can freeze holder accounts ({freeze_value}).",
                    penalty=30,
                    hard_block=True,
                    observed_value=freeze_value,
                    threshold_value="revoked",
                )
            )
            hard_blocks.append("FREEZE_AUTHORITY_ACTIVE")
            score -= 30

        # 2. Liquidity Depth & Wash-Trade Ratio
        raw_liq = pool.reserve_usd
        liq = raw_liq if (math.isfinite(raw_liq) and raw_liq >= 0.0) else 0.0
        raw_vol24 = pool.volume_h24_usd if (math.isfinite(pool.volume_h24_usd) and pool.volume_h24_usd >= 0.0) else 0.0
        vol_to_liq = round(raw_vol24 / liq, 2) if liq > 0 else 0.0
        if not math.isfinite(raw_liq) or raw_liq < 0.0:
            flags.append(
                RiskFlag(
                    code="INVALID_LIQUIDITY_DATA",
                    severity=RiskTier.CRITICAL,
                    title="Invalid Pool Liquidity Value",
                    detail=f"Observed pool reserve value ({raw_liq}) is invalid or non-finite.",
                    penalty=40,
                    hard_block=True,
                    observed_value=str(raw_liq),
                    threshold_value=policy.min_liquidity_usd,
                )
            )
            hard_blocks.append("INVALID_LIQUIDITY_DATA")
            score -= 40
        elif liq < policy.min_liquidity_usd:
            is_extreme = liq < (policy.min_liquidity_usd * 0.4)
            penalty = 35 if is_extreme else 20
            flags.append(
                RiskFlag(
                    code="LOW_LIQUIDITY",
                    severity=RiskTier.CRITICAL if is_extreme else RiskTier.HIGH,
                    title="Insufficient Pool Liquidity",
                    detail=f"Pool reserve is ${liq:,.2f}, below minimum policy threshold ${policy.min_liquidity_usd:,.2f}.",
                    penalty=penalty,
                    hard_block=True,
                    observed_value=round(liq, 2),
                    threshold_value=policy.min_liquidity_usd,
                )
            )
            hard_blocks.append("LOW_LIQUIDITY")
            score -= penalty
        elif vol_to_liq > 60.0:
            flags.append(
                RiskFlag(
                    code="EXTREME_VOLUME_TO_LIQ",
                    severity=RiskTier.MEDIUM,
                    title="Elevated Volume-to-Liquidity Ratio",
                    detail=f"24h volume is {vol_to_liq:.1f}x pool liquidity (potential wash trading or high-frequency churn).",
                    penalty=8,
                    observed_value=vol_to_liq,
                    threshold_value=60.0,
                )
            )
            score -= 8

        # 3. Holder Concentration (excluding labeled LP vaults!)
        # Distinguish established high-cap Solana assets (where CEX omnibus & DAO vaults
        # appear in top-10) from long-tail tokens (strict hard-block on whale concentration).
        raw_fdv = pool.fdv_usd if (math.isfinite(pool.fdv_usd) and pool.fdv_usd >= 0.0) else 0.0
        is_wrapped_sol = (
            token_info.address == WRAPPED_SOL_MINT or pool.base_token_address == WRAPPED_SOL_MINT
        )
        is_established_high_cap = is_wrapped_sol or (
            raw_fdv >= 50_000_000.0
            and liq >= 150_000.0
            and token_info.holder_count >= 10_000
            and token_info.gt_score >= 55.0
        )

        non_lp_holders = [
            h
            for h in top_holders
            if (h.label or "").strip().upper() not in ("LP", "POOL", "AMM")
            and math.isfinite(h.percentage)
            and h.percentage >= 0.0
        ]
        non_lp_top_10_pct = round(sum(h.percentage for h in non_lp_holders[:10]), 3)
        largest_non_lp_pct = round(max((h.percentage for h in non_lp_holders), default=0.0), 3)
        effective_top10 = non_lp_top_10_pct if non_lp_holders else token_info.top_10_holder_pct

        if "top_holders" not in missing_set and effective_top10 > policy.max_top10_non_lp_pct:
            if is_established_high_cap:
                flags.append(
                    RiskFlag(
                        code="HIGH_CAP_CUSTODY_CONCENTRATION",
                        severity=RiskTier.MEDIUM,
                        title="High-Cap Top-10 Concentration (CEX / DAO Custody)",
                        detail=(
                            f"Top 10 non-LP wallets hold {effective_top10:.1f}% on an established high-cap "
                            f"asset (${raw_fdv:,.0f} FDV, {token_info.holder_count:,} holders; typically CEX/DAO vaults)."
                        ),
                        penalty=10,
                        hard_block=False,
                        observed_value=effective_top10,
                        threshold_value=policy.max_top10_non_lp_pct,
                    )
                )
                score -= 10
            else:
                flags.append(
                    RiskFlag(
                        code="WHALE_CONCENTRATION",
                        severity=RiskTier.HIGH,
                        title="High Top-10 Non-LP Holder Concentration",
                        detail=(
                            f"Top 10 non-LP wallets hold {effective_top10:.2f}% of supply "
                            f"(policy max {policy.max_top10_non_lp_pct:.1f}%)."
                        ),
                        penalty=22,
                        hard_block=True,
                        observed_value=effective_top10,
                        threshold_value=policy.max_top10_non_lp_pct,
                    )
                )
                hard_blocks.append("WHALE_CONCENTRATION")
                score -= 22

        if (
            "top_holders" not in missing_set
            and largest_non_lp_pct > policy.max_single_non_lp_holder_pct
            and not is_established_high_cap
        ):
            flags.append(
                RiskFlag(
                    code="SINGLE_WHALE_DOMINANCE",
                    severity=RiskTier.HIGH,
                    title="Single Non-LP Wallet Dominance",
                    detail=(
                        f"Largest non-LP wallet holds {largest_non_lp_pct:.2f}% "
                        f"(policy max {policy.max_single_non_lp_holder_pct:.1f}%)."
                    ),
                    penalty=15,
                    hard_block=largest_non_lp_pct > (policy.max_single_non_lp_holder_pct * 1.5),
                    observed_value=largest_non_lp_pct,
                    threshold_value=policy.max_single_non_lp_holder_pct,
                )
            )
            if largest_non_lp_pct > (policy.max_single_non_lp_holder_pct * 1.5):
                hard_blocks.append("SINGLE_WHALE_DOMINANCE")
            score -= 15

        # Wrapped SOL / mega-pool native assets can report low ephemeral SPL holder counts on indexers
        ignore_native_holder_artifact = is_wrapped_sol or (
            liq >= 10_000_000.0 and token_info.gt_score >= 70.0
        )
        if (
            "token_info" not in missing_set
            and not ignore_native_holder_artifact
            and token_info.holder_count < policy.min_holder_count
        ):
            flags.append(
                RiskFlag(
                    code="THIN_HOLDER_BASE",
                    severity=RiskTier.HIGH,
                    title="Thin Holder Distribution",
                    detail=f"Only {token_info.holder_count} holders (minimum {policy.min_holder_count}).",
                    penalty=15,
                    hard_block=token_info.holder_count < 25,
                    observed_value=token_info.holder_count,
                    threshold_value=policy.min_holder_count,
                )
            )
            if token_info.holder_count < 25:
                hard_blocks.append("THIN_HOLDER_BASE")
            score -= 15

        # 4. Unmatched Sell-Only Top-Trader Flow Detector (CoinGecko Analyst+ /top_traders)
        insider_dumpers: list[InsiderDumper] = []
        for trader in top_traders:
            if trader.is_zero_cost_dumper:
                insider_dumpers.append(
                    InsiderDumper(
                        wallet_address=trader.address,
                        total_buy_count=trader.total_buy_count,
                        total_buy_usd=round(trader.total_buy_usd, 2),
                        total_sell_count=trader.total_sell_count,
                        total_sell_usd=round(trader.total_sell_usd, 2),
                        realized_pnl_usd=round(trader.realized_pnl_usd, 2),
                        explorer_url=trader.explorer_url,
                    )
                )

        zero_cost_dump_total = round(sum(d.total_sell_usd for d in insider_dumpers), 2)
        smart_money_pnl = round(
            sum(t.realized_pnl_usd for t in top_traders if not t.is_zero_cost_dumper), 2
        )
        dump_to_liq_pct = round((zero_cost_dump_total / liq) * 100.0, 2) if liq > 0 else None
        is_material_dump = (liq < 10_000_000.0) or (
            dump_to_liq_pct is not None and dump_to_liq_pct >= 2.0
        )
        trader_sample_n = len(top_traders)
        ratio_clause = (
            f"{dump_to_liq_pct:.1f}% of ${liq:,.2f} pool reserve "
            f"(${zero_cost_dump_total:,.2f} / ${liq:,.2f})"
            if dump_to_liq_pct is not None
            else "pool reserve is $0 so ratio to liquidity cannot be computed"
        )
        dump_scope_note = (
            f"Source: CoinGecko /top_traders (top {trader_sample_n} indexed traders on Solana). "
            "'No recorded DEX buys' means total_buy_count=0 and total_buy_usd<=$1 in this indexed dataset; "
            "it does not prove wallets never purchased tokens off-DEX, on a CEX, or via another wallet/airdrop."
        )

        if (
            "top_traders" not in missing_set
            and zero_cost_dump_total >= policy.max_zero_cost_dump_usd
            and is_material_dump
        ):
            flags.append(
                RiskFlag(
                    code="ZERO_COST_INSIDER_DUMP",
                    severity=RiskTier.CRITICAL,
                    title="Heavy Sell-Only Top-Trader Flow (No Indexed DEX Buys)",
                    detail=(
                        f"{len(insider_dumpers)} of {trader_sample_n} indexed top trader(s) sold "
                        f"${zero_cost_dump_total:,.2f} ({ratio_clause}) with no DEX buys recorded "
                        f"in CoinGecko /top_traders (policy limit ${policy.max_zero_cost_dump_usd:,.2f})."
                    ),
                    scope_note=dump_scope_note,
                    penalty=28,
                    hard_block=True,
                    observed_value=zero_cost_dump_total,
                    threshold_value=policy.max_zero_cost_dump_usd,
                )
            )
            hard_blocks.append("ZERO_COST_INSIDER_DUMP")
            score -= 28
        elif "top_traders" not in missing_set and insider_dumpers and is_material_dump:
            flags.append(
                RiskFlag(
                    code="ZERO_COST_SELLERS_PRESENT",
                    severity=RiskTier.MEDIUM,
                    title="Sell-Only Top-Trader Activity Observed (Below Block Threshold)",
                    detail=(
                        f"{len(insider_dumpers)} of {trader_sample_n} indexed top trader(s) sold "
                        f"${zero_cost_dump_total:,.2f} ({ratio_clause}) with no DEX buys recorded "
                        f"in CoinGecko /top_traders (policy block limit ${policy.max_zero_cost_dump_usd:,.2f})."
                    ),
                    scope_note=dump_scope_note,
                    penalty=10,
                    observed_value=zero_cost_dump_total,
                    threshold_value=policy.max_zero_cost_dump_usd,
                )
            )
            score -= 10

        # 5. Anomalous Trades & Sell Pressure
        total_trades = len(recent_trades)
        anomalous_count = sum(1 for t in recent_trades if t.is_anomalous)
        anomalous_pct = round((anomalous_count / total_trades) * 100.0, 2) if total_trades else 0.0
        buy_sell_ratio = (
            round(pool.buys_h1 / pool.sells_h1, 2)
            if pool.sells_h1 > 0
            else float(pool.buys_h1)
        )

        if anomalous_pct > policy.max_anomalous_trade_pct:
            flags.append(
                RiskFlag(
                    code="ANOMALOUS_TRADE_FLOW",
                    severity=RiskTier.HIGH,
                    title="Anomalous DEX Trade Flow Flagged",
                    detail=(
                        f"{anomalous_count}/{total_trades} recent trades ({anomalous_pct:.1f}%) "
                        "flagged anomalous by CoinGecko."
                    ),
                    penalty=18,
                    hard_block=anomalous_pct > 25.0,
                    observed_value=anomalous_pct,
                    threshold_value=policy.max_anomalous_trade_pct,
                )
            )
            if anomalous_pct > 25.0:
                hard_blocks.append("ANOMALOUS_TRADE_FLOW")
            score -= 18

        # 6. 1-Minute OHLCV Volatility Spike Check
        volatility_pct = self._compute_1m_volatility(ohlcv_1m)
        if volatility_pct > policy.max_1m_volatility_pct:
            flags.append(
                RiskFlag(
                    code="EXTREME_1M_VOLATILITY",
                    severity=RiskTier.HIGH,
                    title="Extreme Minute-Level Price Volatility",
                    detail=(
                        f"Recent 1m OHLCV swing reached {volatility_pct:.1f}% "
                        f"(policy cap {policy.max_1m_volatility_pct:.1f}%)."
                    ),
                    penalty=14,
                    observed_value=volatility_pct,
                    threshold_value=policy.max_1m_volatility_pct,
                )
            )
            score -= 14

        # 7. GeckoTerminal Score & 7d Holder Trend
        if token_info.gt_score > 0 and token_info.gt_score < policy.min_gt_score:
            flags.append(
                RiskFlag(
                    code="LOW_GT_SCORE",
                    severity=RiskTier.MEDIUM,
                    title="Low CoinGecko Onchain Trust Score",
                    detail=f"GT Score is {token_info.gt_score:.1f}/100 (policy floor {policy.min_gt_score:.1f}).",
                    penalty=12,
                    observed_value=round(token_info.gt_score, 1),
                    threshold_value=policy.min_gt_score,
                )
            )
            score -= 12

        holders_delta_pct = self._compute_holders_delta(holders_chart)
        if holders_delta_pct is not None and holders_delta_pct < -15.0:
            flags.append(
                RiskFlag(
                    code="HOLDER_EXODUS",
                    severity=RiskTier.MEDIUM,
                    title="7-Day Holder Count Contraction",
                    detail=f"Holder count dropped {holders_delta_pct:.1f}% over the last 7 days.",
                    penalty=10,
                    observed_value=holders_delta_pct,
                )
            )
            score -= 10

        # Attach deterministic 3-category classification & provenance metadata to EVERY finding
        self._enrich_flags_provenance(flags, receipts or [], onchain_security, eval_now)

        # Final Score, Tier, Verdict & Separated StructuredRiskAssessment
        safety_score = max(0, min(100, round(score)))
        has_uncertainty_warning = bool(
            missing_critical_forensics
            or stale_sources
            or freshness_status == "unknown"
            or mint_status == "unknown"
            or freeze_status == "unknown"
            or contradiction_detected
        )

        # Separate observed hard risks from pure data-unavailability blocks
        unknown_only_codes = {
            "DATA_UNAVAILABLE_SECURITY",
            "DATA_UNAVAILABLE_FORENSICS",
            "DATA_FRESHNESS_UNKNOWN",
            "ONCHAIN_RPC_UNAVAILABLE",
        }
        observed_hard_blocks = [code for code in hard_blocks if code not in unknown_only_codes]

        if hard_blocks or safety_score < 45:
            risk_tier = RiskTier.CRITICAL if (hard_blocks or safety_score < 30) else RiskTier.HIGH
            verdict = Verdict.BLOCK
        elif (clock_skew_detected and max_age_seconds is None) or contradiction_detected:
            risk_tier = RiskTier.HIGH
            verdict = Verdict.UNKNOWN
        elif safety_score < 72 or has_uncertainty_warning:
            risk_tier = RiskTier.MEDIUM
            verdict = Verdict.CAUTION
        else:
            risk_tier = RiskTier.LOW
            verdict = Verdict.ALLOW

        # Compute separated evidence coverage, confidence, severity, and canonical assessment verdict
        cg_core = ("token_info", "top_holders", "top_traders", "recent_trades", "ohlcv_1m", "holders_chart")
        expected_feeds = len(cg_core) + (1 if onchain_security is not None else 0)
        present_feeds = sum(1 for src in cg_core if src not in missing_set) + (
            1 if (onchain_security is not None and onchain_security.rpc_verified) else 0
        )
        evidence_coverage = round(present_feeds / max(1, expected_feeds), 2)

        observed_cnt = sum(1 for f in flags if f.category == FindingCategory.OBSERVED_RISK)
        warning_cnt = sum(1 for f in flags if f.category == FindingCategory.WARNING)
        unknown_cnt = sum(1 for f in flags if f.category == FindingCategory.UNKNOWN)

        if freshness_status != "fresh" or evidence_coverage < 0.6 or contradiction_detected:
            confidence = "LOW"
        elif evidence_coverage < 0.85 or unknown_cnt > 0:
            confidence = "MEDIUM"
        else:
            confidence = "HIGH"

        if observed_hard_blocks or (verdict == Verdict.BLOCK and observed_cnt > 0):
            assessment_verdict = "BLOCK"
        elif (
            freshness_status != "fresh"
            or evidence_coverage < 0.6
            or contradiction_detected
            or verdict == Verdict.UNKNOWN
            or (verdict == Verdict.BLOCK and not observed_hard_blocks)
        ):
            assessment_verdict = "UNKNOWN"
        elif verdict == Verdict.CAUTION:
            assessment_verdict = "WARN"
        else:
            assessment_verdict = "ALLOW"

        sev_rank = {RiskTier.LOW: 0, RiskTier.MEDIUM: 1, RiskTier.HIGH: 2, RiskTier.CRITICAL: 3}
        max_flag_sev = max((f.severity for f in flags), key=lambda s: sev_rank[s], default=RiskTier.LOW)
        assessment_severity = max_flag_sev if sev_rank[max_flag_sev] >= sev_rank[risk_tier] else risk_tier

        assessment = StructuredRiskAssessment(
            verdict=assessment_verdict,
            severity=assessment_severity,
            evidence_coverage=evidence_coverage,
            confidence=confidence,
            data_freshness=freshness_status.upper(),
            observed_risk_count=observed_cnt,
            warning_count=warning_cnt,
            unknown_count=unknown_cnt,
            contradiction_detected=contradiction_detected,
            onchain_rpc_verified=bool(onchain_security and onchain_security.rpc_verified),
        )

        vol_h1_clean = (
            pool.volume_h1_usd
            if (math.isfinite(pool.volume_h1_usd) and pool.volume_h1_usd >= 0.0)
            else 0.0
        )
        vol_m5_clean = (
            pool.volume_m5_usd
            if (math.isfinite(pool.volume_m5_usd) and pool.volume_m5_usd >= 0.0)
            else 0.0
        )
        vol_accel: float | None = None
        if raw_vol24 > 0 and vol_h1_clean > 0:
            hourly_avg_24h = raw_vol24 / 24.0
            if hourly_avg_24h > 0:
                vol_accel = round(vol_h1_clean / hourly_avg_24h, 2)

        pool_age_hours = self._compute_pool_age_hours(pool.pool_created_at, eval_now)

        metrics = ForensicMetrics(
            price_usd=pool.base_price_usd,
            fdv_usd=round(pool.fdv_usd, 2) if math.isfinite(pool.fdv_usd) else 0.0,
            market_cap_usd=(
                round(pool.market_cap_usd, 2)
                if pool.market_cap_usd is not None and math.isfinite(pool.market_cap_usd)
                else None
            ),
            liquidity_usd=round(liq, 2),
            volume_m5_usd=round(vol_m5_clean, 2),
            volume_h1_usd=round(vol_h1_clean, 2),
            volume_h24_usd=round(raw_vol24, 2),
            volume_to_liquidity_24h=vol_to_liq,
            volume_acceleration_ratio=vol_accel,
            price_change_h1_pct=round(pool.price_change_h1_pct, 2),
            price_change_h24_pct=round(pool.price_change_h24_pct, 2),
            buys_h1=pool.buys_h1,
            sells_h1=pool.sells_h1,
            holder_count=token_info.holder_count,
            top_10_holder_pct=round(token_info.top_10_holder_pct, 3),
            non_lp_top_10_pct=non_lp_top_10_pct,
            largest_non_lp_holder_pct=largest_non_lp_pct,
            gt_score=round(token_info.gt_score, 2),
            anomalous_trade_count=anomalous_count,
            anomalous_trade_pct=anomalous_pct,
            buy_sell_ratio_h1=buy_sell_ratio,
            zero_cost_dumper_count=len(insider_dumpers),
            zero_cost_dump_total_usd=zero_cost_dump_total,
            smart_money_realized_pnl_usd=smart_money_pnl,
            ohlcv_1m_volatility_pct=volatility_pct,
            holders_7d_delta_pct=holders_delta_pct,
            pool_created_at=pool.pool_created_at,
            pool_age_hours=pool_age_hours,
        )

        ordered_ohlcv = sorted(ohlcv_1m, key=lambda c: c.timestamp)[-24:]
        ordered_holders = [
            HolderPoint(date=str(dt), count=cnt) for dt, cnt in (holders_chart or [])
        ][-14:]

        dossier = ForensicDossier(
            token_address=token_info.address or pool.base_token_address,
            pool_address=pool.pool_address,
            symbol=token_info.symbol or pool.name.split("/")[0].strip(),
            name=token_info.name or pool.name,
            decimals=token_info.decimals,
            image_url=token_info.image_url,
            dex=pool.dex,
            pair_name=pool.name,
            pool_source_endpoint=pool.source_endpoint,
            generated_at=eval_now,
            data_oldest_fetched_at=oldest_fetched_at,
            freshness_status=freshness_status,
            safety_score=safety_score,
            risk_tier=risk_tier,
            verdict=verdict,
            hard_block_reasons=hard_blocks,
            flags=flags,
            insider_dumpers=insider_dumpers,
            top_traders_sampled=trader_sample_n,
            metrics=metrics,
            ohlcv_1m=ordered_ohlcv,
            holders_7d=ordered_holders,
            mint_authority_active=mint_active,
            freeze_authority_active=freeze_active,
            mint_authority_status=mint_status,
            freeze_authority_status=freeze_status,
            is_honeypot=token_info.is_honeypot,
            launchpad_graduated=token_info.launchpad_graduated,
            data_missing_sources=missing_list,
            data_stale_sources=stale_sources,
            data_fresh_sources=fresh_sources,
            data_freshness_seconds=max_age_seconds,
            clock_skew_detected=clock_skew_detected,
            receipts=receipts or [],
            onchain_security=onchain_security,
            assessment=assessment,
        )
        dossier.dossier_hash = self._hash_dossier(dossier)
        return dossier

    @staticmethod
    def _enrich_flags_provenance(
        flags: list[RiskFlag],
        receipts: list[RawDataReceipt],
        onchain_security: SolanaTokenSecuritySnapshot | None,
        eval_now: datetime,
    ) -> None:
        """Guarantees every finding has a 3-way category, data source, timestamp, and evidence ref."""
        unknown_codes = {
            "DATA_UNAVAILABLE_SECURITY",
            "DATA_UNAVAILABLE_FORENSICS",
            "PARTIAL_DATA_UNAVAILABLE",
            "DATA_FRESHNESS_UNKNOWN",
            "STALE_MARKET_DATA",
            "AUTHORITY_STATUS_UNKNOWN",
            "INVALID_LIQUIDITY_DATA",
            "ONCHAIN_RPC_UNAVAILABLE",
        }
        observed_codes = {
            "KILL_SWITCH_ACTIVE",
            "HONEYPOT_DETECTED",
            "MINT_AUTHORITY_ACTIVE",
            "FREEZE_AUTHORITY_ACTIVE",
            "LOW_LIQUIDITY",
            "WHALE_CONCENTRATION",
            "SINGLE_WHALE_DOMINANCE",
            "THIN_HOLDER_BASE",
            "ZERO_COST_INSIDER_DUMP",
            "ANOMALOUS_TRADE_FLOW",
            "TOKEN_2022_PERMANENT_DELEGATE",
            "TOKEN_2022_DEFAULT_FROZEN",
            "TOKEN_2022_TRANSFER_HOOK",
        }
        source_map: dict[str, tuple[str, str]] = {
            "KILL_SWITCH_ACTIVE": ("TailGuard PolicyGate", ""),
            "DATA_UNAVAILABLE_SECURITY": ("CoinGecko /tokens/{addr}/info", "/info"),
            "DATA_UNAVAILABLE_FORENSICS": ("CoinGecko /top_holders & /top_traders", "top_"),
            "PARTIAL_DATA_UNAVAILABLE": ("CoinGecko Onchain Telemetry", "/pools"),
            "DATA_FRESHNESS_UNKNOWN": ("CoinGecko Receipts", ""),
            "STALE_MARKET_DATA": ("CoinGecko Receipts", ""),
            "AUTHORITY_STATUS_UNKNOWN": ("CoinGecko /tokens/{addr}/info", "/info"),
            "HONEYPOT_DETECTED": ("CoinGecko /tokens/{addr}/info", "/info"),
            "MINT_AUTHORITY_ACTIVE": ("CoinGecko /tokens/{addr}/info", "/info"),
            "FREEZE_AUTHORITY_ACTIVE": ("CoinGecko /tokens/{addr}/info", "/info"),
            "INVALID_LIQUIDITY_DATA": ("CoinGecko /pools", "pools"),
            "LOW_LIQUIDITY": ("CoinGecko /pools", "pools"),
            "EXTREME_VOLUME_TO_LIQ": ("CoinGecko /pools", "pools"),
            "WHALE_CONCENTRATION": ("CoinGecko /top_holders", "top_holders"),
            "HIGH_CAP_CUSTODY_CONCENTRATION": ("CoinGecko /top_holders", "top_holders"),
            "SINGLE_WHALE_DOMINANCE": ("CoinGecko /top_holders", "top_holders"),
            "THIN_HOLDER_BASE": ("CoinGecko /tokens/{addr}/info", "/info"),
            "ZERO_COST_INSIDER_DUMP": ("CoinGecko /top_traders", "top_traders"),
            "ZERO_COST_SELLERS_PRESENT": ("CoinGecko /top_traders", "top_traders"),
            "ANOMALOUS_TRADE_FLOW": ("CoinGecko /pools/{pool}/trades", "/trades"),
            "EXTREME_1M_VOLATILITY": ("CoinGecko /pools/{pool}/ohlcv/minute", "/ohlcv"),
            "LOW_GT_SCORE": ("CoinGecko /tokens/{addr}/info", "/info"),
            "HOLDER_EXODUS": ("CoinGecko /holders_chart", "holders_chart"),
        }

        def _match_receipt(needle: str) -> RawDataReceipt | None:
            if not receipts:
                return None
            if needle:
                for r in receipts:
                    if needle in r.endpoint:
                        return r
            return receipts[0]

        for flag in flags:
            if flag.code in unknown_codes:
                flag.category = FindingCategory.UNKNOWN
            elif flag.code in observed_codes or flag.hard_block:
                if flag.code != "SOURCE_CONTRADICTION_AUTHORITY":
                    flag.category = FindingCategory.OBSERVED_RISK
            elif flag.code != "SOURCE_CONTRADICTION_AUTHORITY" and not flag.code.startswith("TOKEN_2022_"):
                flag.category = FindingCategory.WARNING

            if flag.code in ("MINT_AUTHORITY_ACTIVE", "FREEZE_AUTHORITY_ACTIVE") and onchain_security and onchain_security.rpc_verified:
                flag.data_source = "Solana RPC (getAccountInfo) + CoinGecko /tokens/{addr}/info"
                flag.observed_at = onchain_security.fetched_at
                flag.evidence_ref = onchain_security.evidence_ref
                continue

            if flag.code in source_map:
                src_label, needle = source_map[flag.code]
                flag.data_source = src_label
                rcpt = _match_receipt(needle)
                if flag.observed_at is None:
                    flag.observed_at = rcpt.fetched_at if rcpt else eval_now
                if flag.evidence_ref is None and rcpt is not None:
                    flag.evidence_ref = f"sha256:{rcpt.sha256_prefix}"
            else:
                if flag.observed_at is None:
                    flag.observed_at = eval_now

    @staticmethod
    def _authority_status(val: str | bool | None, *, source_missing: bool = False) -> str:
        """Return explicit 'active' | 'revoked' | 'unknown' for SPL authority fields."""
        if source_missing:
            return "unknown"
        if val is None:
            return "revoked"
        if isinstance(val, bool):
            return "active" if val else "revoked"
        normalized = str(val).strip().lower()
        if normalized in ("unknown", ""):
            return "unknown"
        if normalized in ("no", "false", "none", "null", "0", "revoked", "disabled"):
            return "revoked"
        return "active"

    @staticmethod
    def _is_authority_active(val: str | bool | None) -> bool:
        """CoinGecko returns 'no'/'false'/'revoked'/None when authority is disabled."""
        return ForensicsEngine._authority_status(val) == "active"

    @staticmethod
    def _compute_1m_volatility(candles: list[OHLCVCandle]) -> float:
        if len(candles) < 2:
            return 0.0
        highs = [c.high for c in candles if c.high > 0]
        lows = [c.low for c in candles if c.low > 0]
        if not highs or not lows:
            return 0.0
        max_h = max(highs)
        min_l = min(lows)
        if min_l <= 0:
            return 0.0
        swing_pct = ((max_h - min_l) / min_l) * 100.0
        if not math.isfinite(swing_pct):
            return 0.0
        return round(swing_pct, 2)

    @staticmethod
    def _compute_pool_age_hours(pool_created_at: str | None, eval_now: datetime) -> float | None:
        if not pool_created_at:
            return None
        try:
            cleaned = pool_created_at.strip().replace("Z", "+00:00")
            created_dt = datetime.fromisoformat(cleaned)
            if created_dt.tzinfo is None:
                created_dt = created_dt.replace(tzinfo=UTC)
            else:
                created_dt = created_dt.astimezone(UTC)
            delta_hours = (eval_now - created_dt).total_seconds() / 3600.0
            if not math.isfinite(delta_hours) or delta_hours < 0:
                return None
            return round(delta_hours, 2)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _compute_holders_delta(chart: list[tuple[str, int]] | None) -> float | None:
        if not chart or len(chart) < 2:
            return None
        start_val = chart[0][1]
        end_val = chart[-1][1]
        if start_val <= 0:
            return None
        return round(((end_val - start_val) / start_val) * 100.0, 2)

    @staticmethod
    def _hash_dossier(dossier: ForensicDossier) -> str:
        canonical = json.dumps(
            {
                "token": dossier.token_address,
                "pool": dossier.pool_address,
                "score": dossier.safety_score,
                "verdict": dossier.verdict.value,
                "blocks": dossier.hard_block_reasons,
                "metrics": dossier.metrics.model_dump(),
            },
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

