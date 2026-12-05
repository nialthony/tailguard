"""Deterministic Long-Tail Forensics Engine powered by CoinGecko Analyst+ data."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from enum import Enum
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


class RiskTier(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Verdict(str, Enum):
    ALLOW = "ALLOW"
    CAUTION = "CAUTION"
    BLOCK = "BLOCK"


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
    kill_switch_active: bool = False


class RiskFlag(BaseModel):
    code: str
    severity: RiskTier
    title: str
    detail: str
    penalty: int = 0
    hard_block: bool = False
    observed_value: Any = None
    threshold_value: Any = None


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
    liquidity_usd: float = 0.0
    volume_h1_usd: float = 0.0
    volume_h24_usd: float = 0.0
    volume_to_liquidity_24h: float = 0.0
    price_change_h1_pct: float = 0.0
    price_change_h24_pct: float = 0.0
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


class HolderPoint(BaseModel):
    date: str
    count: int


class ForensicDossier(BaseModel):
    """Immutable deterministic forensic verdict grounded in raw CoinGecko Analyst data."""

    token_address: str
    pool_address: str
    symbol: str
    name: str
    image_url: str | None = None
    dex: str
    pair_name: str
    generated_at: datetime
    safety_score: int = Field(ge=0, le=100)
    risk_tier: RiskTier
    verdict: Verdict
    hard_block_reasons: list[str] = Field(default_factory=list)
    flags: list[RiskFlag] = Field(default_factory=list)
    insider_dumpers: list[InsiderDumper] = Field(default_factory=list)
    metrics: ForensicMetrics
    ohlcv_1m: list[OHLCVCandle] = Field(default_factory=list)
    holders_7d: list[HolderPoint] = Field(default_factory=list)
    mint_authority_active: bool = False
    freeze_authority_active: bool = False
    is_honeypot: str | bool = "unknown"
    launchpad_graduated: bool | None = None
    receipts: list[RawDataReceipt] = Field(default_factory=list)
    dossier_hash: str = ""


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
        policy_override: PolicyThresholds | None = None,
    ) -> ForensicDossier:
        policy = policy_override or self.policy
        score = 100
        flags: list[RiskFlag] = []
        hard_blocks: list[str] = []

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

        # 1. Mint / Freeze Authority & Honeypot Checks
        mint_active = self._is_authority_active(token_info.mint_authority)
        freeze_active = self._is_authority_active(token_info.freeze_authority)
        honeypot_flagged = str(token_info.is_honeypot).lower() in ("true", "yes", "1")

        if honeypot_flagged:
            flags.append(
                RiskFlag(
                    code="HONEYPOT_DETECTED",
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
                    severity=RiskTier.CRITICAL,
                    title="Mint Authority Not Revoked",
                    detail=f"Creator can mint unlimited supply ({token_info.mint_authority}).",
                    penalty=30,
                    hard_block=True,
                    observed_value=token_info.mint_authority,
                )
            )
            hard_blocks.append("MINT_AUTHORITY_ACTIVE")
            score -= 30

        if freeze_active:
            flags.append(
                RiskFlag(
                    code="FREEZE_AUTHORITY_ACTIVE",
                    severity=RiskTier.CRITICAL,
                    title="Freeze Authority Not Revoked",
                    detail=f"Creator can freeze holder accounts ({token_info.freeze_authority}).",
                    penalty=30,
                    hard_block=True,
                    observed_value=token_info.freeze_authority,
                )
            )
            hard_blocks.append("FREEZE_AUTHORITY_ACTIVE")
            score -= 30

        # 2. Liquidity Depth & Wash-Trade Ratio
        liq = pool.reserve_usd
        vol_to_liq = round(pool.volume_h24_usd / liq, 2) if liq > 0 else 0.0
        if liq < policy.min_liquidity_usd:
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
        non_lp_holders = [
            h for h in top_holders if (h.label or "").strip().upper() not in ("LP", "POOL", "AMM")
        ]
        non_lp_top_10_pct = round(sum(h.percentage for h in non_lp_holders[:10]), 3)
        largest_non_lp_pct = round(max((h.percentage for h in non_lp_holders), default=0.0), 3)
        effective_top10 = non_lp_top_10_pct if non_lp_holders else token_info.top_10_holder_pct

        if effective_top10 > policy.max_top10_non_lp_pct:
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

        if largest_non_lp_pct > policy.max_single_non_lp_holder_pct:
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

        if token_info.holder_count < policy.min_holder_count:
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

        # 4. Zero-Cost Insider Dump Detector (Analyst+ /top_traders)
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
        dump_to_liq_pct = round((zero_cost_dump_total / liq) * 100.0, 2) if liq > 0 else 100.0
        is_material_dump = (liq < 10_000_000.0) or (dump_to_liq_pct >= 2.0)

        if zero_cost_dump_total >= policy.max_zero_cost_dump_usd and is_material_dump:
            flags.append(
                RiskFlag(
                    code="ZERO_COST_INSIDER_DUMP",
                    severity=RiskTier.CRITICAL,
                    title="Zero-Cost Insider / Dev Dumping Detected",
                    detail=(
                        f"{len(insider_dumpers)} wallet(s) sold ${zero_cost_dump_total:,.2f} "
                        f"({dump_to_liq_pct:.1f}% of pool liquidity) with ZERO onchain buys "
                        f"(policy max ${policy.max_zero_cost_dump_usd:,.2f})."
                    ),
                    penalty=28,
                    hard_block=True,
                    observed_value=zero_cost_dump_total,
                    threshold_value=policy.max_zero_cost_dump_usd,
                )
            )
            hard_blocks.append("ZERO_COST_INSIDER_DUMP")
            score -= 28
        elif insider_dumpers and is_material_dump:
            flags.append(
                RiskFlag(
                    code="ZERO_COST_SELLERS_PRESENT",
                    severity=RiskTier.MEDIUM,
                    title="Zero-Cost Sellers Observed",
                    detail=(
                        f"{len(insider_dumpers)} wallet(s) sold ${zero_cost_dump_total:,.2f} "
                        "without prior DEX buys (possible airdrop/team allocation)."
                    ),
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

        # Final Score, Tier & Verdict
        safety_score = max(0, min(100, int(round(score))))
        if hard_blocks or safety_score < 45:
            risk_tier = RiskTier.CRITICAL if (hard_blocks or safety_score < 30) else RiskTier.HIGH
            verdict = Verdict.BLOCK
        elif safety_score < 72:
            risk_tier = RiskTier.MEDIUM
            verdict = Verdict.CAUTION
        else:
            risk_tier = RiskTier.LOW
            verdict = Verdict.ALLOW

        metrics = ForensicMetrics(
            price_usd=pool.base_price_usd,
            fdv_usd=round(pool.fdv_usd, 2),
            liquidity_usd=round(liq, 2),
            volume_h1_usd=round(pool.volume_h1_usd, 2),
            volume_h24_usd=round(pool.volume_h24_usd, 2),
            volume_to_liquidity_24h=vol_to_liq,
            price_change_h1_pct=round(pool.price_change_h1_pct, 2),
            price_change_h24_pct=round(pool.price_change_h24_pct, 2),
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
            image_url=token_info.image_url,
            dex=pool.dex,
            pair_name=pool.name,
            generated_at=datetime.now(timezone.utc),
            safety_score=safety_score,
            risk_tier=risk_tier,
            verdict=verdict,
            hard_block_reasons=hard_blocks,
            flags=flags,
            insider_dumpers=insider_dumpers,
            metrics=metrics,
            ohlcv_1m=ordered_ohlcv,
            holders_7d=ordered_holders,
            mint_authority_active=mint_active,
            freeze_authority_active=freeze_active,
            is_honeypot=token_info.is_honeypot,
            launchpad_graduated=token_info.launchpad_graduated,
            receipts=receipts or [],
        )
        dossier.dossier_hash = self._hash_dossier(dossier)
        return dossier

    @staticmethod
    def _is_authority_active(val: str | bool | None) -> bool:
        """CoinGecko returns 'no'/'false'/'revoked'/None when authority is disabled."""
        if val is None or isinstance(val, bool):
            return bool(val)
        normalized = str(val).strip().lower()
        return normalized not in (
            "",
            "no",
            "false",
            "none",
            "null",
            "0",
            "revoked",
            "unknown",
            "disabled",
        )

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

