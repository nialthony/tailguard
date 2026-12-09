"""Phase 1: Evidence-Based Long-Tail Intelligence Radar for Solana Agent Discovery.

Computes an explainable, configurable Opportunity Score to prioritize agent research.
IMPORTANT: The Opportunity Score is a research-prioritization heuristic using configurable
hypothesis weights. It NEVER predicts future price performance and NEVER marks a token safe
because of high volume or missing data.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from app.agent.scout import ScoutReport
from app.engine.forensics import RiskTier, Verdict


class RadarFilter(StrEnum):
    ALL = "all"
    NEW_POOLS = "new_pools"
    TRENDING_POOLS = "trending_pools"
    HIGH_LIQUIDITY = "high_liquidity"
    VOLUME_ACCELERATION = "volume_acceleration"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    HOLDER_GROWTH = "holder_growth"
    INSUFFICIENT_DATA = "insufficient_data"


class OpportunityWeights(BaseModel):
    """Configurable hypothesis weights for research prioritization (must sum to 100%)."""

    market_activity: int = Field(default=20, ge=0, le=100)
    liquidity_quality: int = Field(default=20, ge=0, le=100)
    holder_dynamics: int = Field(default=15, ge=0, le=100)
    wallet_distribution: int = Field(default=15, ge=0, le=100)
    trading_behavior: int = Field(default=15, ge=0, le=100)
    data_reliability: int = Field(default=15, ge=0, le=100)

    @model_validator(mode="after")
    def _check_sum_100(self) -> OpportunityWeights:
        total = (
            self.market_activity
            + self.liquidity_quality
            + self.holder_dynamics
            + self.wallet_distribution
            + self.trading_behavior
            + self.data_reliability
        )
        if total != 100:
            raise ValueError(f"OpportunityWeights must sum to 100 (got {total}).")
        return self


class OpportunityDimensionScore(BaseModel):
    dimension: str
    label: str
    weight_pct: int
    raw_score: float = Field(ge=0.0, le=100.0)
    weighted_points: float = Field(ge=0.0, le=100.0)
    data_available: bool
    status: str  # "measured" | "partial" | "unavailable"
    rationale: str


class RadarSignals(BaseModel):
    liquidity_usd: float
    volume_h1_usd: float
    volume_h24_usd: float
    volume_to_liquidity_24h: float
    volume_acceleration_ratio: float | None = None
    pool_age_hours: float | None = None
    pool_created_at: str | None = None
    price_usd: float
    price_change_h1_pct: float
    price_change_h24_pct: float
    ohlcv_1m_volatility_pct: float | None = None
    holder_count: int | None = None
    holders_7d_delta_pct: float | None = None
    non_lp_top_10_pct: float | None = None
    largest_non_lp_holder_pct: float | None = None
    buy_sell_ratio_h1: float | None = None
    buys_h1: int = 0
    sells_h1: int = 0
    anomalous_trade_pct: float | None = None
    sell_only_top_trader_usd: float | None = None
    mint_authority_status: str = "unknown"
    freeze_authority_status: str = "unknown"
    gt_score: float | None = None
    evidence_coverage: float = Field(ge=0.0, le=1.0)
    freshness_status: str = "unknown"


class RadarCandidate(BaseModel):
    token_address: str
    pool_address: str
    name: str
    symbol: str
    image_url: str | None = None
    dex: str
    pair_name: str
    market_cap_usd: float | None = None
    fdv_usd: float | None = None
    liquidity_usd: float
    volume_h24_usd: float
    pool_age_hours: float | None = None
    pool_created_at: str | None = None
    opportunity_score: float = Field(ge=0.0, le=100.0)
    research_priority: str  # "HIGH_PRIORITY" | "MODERATE_PRIORITY" | "LOW_PRIORITY" | "FLAGGED_HIGH_RISK" | "INSUFFICIENT_DATA"
    risk_verdict: Verdict
    risk_tier: RiskTier
    safety_score: int
    hard_block_reasons: list[str] = Field(default_factory=list)
    matched_filters: list[str] = Field(default_factory=list)
    dimensions: list[OpportunityDimensionScore] = Field(default_factory=list)
    signals: RadarSignals
    source: str
    source_endpoint: str
    last_updated_at: datetime | None = None
    freshness_status: str
    data_missing_sources: list[str] = Field(default_factory=list)
    data_stale_sources: list[str] = Field(default_factory=list)
    attribution: str = "Market and onchain data powered by CoinGecko Analyst API"
    report: ScoutReport


class RadarFeedResponse(BaseModel):
    generated_at: datetime
    applied_filter: str
    total_scanned: int
    returned_count: int
    filter_counts: dict[str, int]
    weights: OpportunityWeights
    methodology_note: str
    attribution: str = "Powered by CoinGecko API"
    candidates: list[RadarCandidate]


EXPECTED_CORE_SOURCES = (
    "token_info",
    "top_holders",
    "top_traders",
    "recent_trades",
    "ohlcv_1m",
    "holders_chart",
)


class IntelligenceRadarEngine:
    """Evaluates CoinGecko-backed ScoutReports into prioritized research candidates."""

    METHODOLOGY_NOTE = (
        "Opportunity Score (0-100) prioritizes long-tail tokens for deeper agent investigation "
        "across 6 configurable hypothesis dimensions (Market Activity 20%, Liquidity Quality 20%, "
        "Holder Dynamics 15%, Wallet Distribution 15%, Trading Behavior 15%, Data Reliability 15%). "
        "It does NOT predict future price returns, does NOT treat high volume as safety, "
        "excludes labeled LP vaults from holder concentration, and scores missing/stale data at 0."
    )

    def __init__(self, weights: OpportunityWeights | None = None) -> None:
        self.weights = weights or OpportunityWeights()

    def score_candidate(
        self,
        report: ScoutReport,
        weights: OpportunityWeights | None = None,
    ) -> RadarCandidate:
        w = weights or self.weights
        d = report.dossier
        m = d.metrics
        missing = set(d.data_missing_sources)

        # Evidence coverage across the 6 forensic sub-datasets
        available_core = sum(1 for src in EXPECTED_CORE_SOURCES if src not in missing)
        evidence_coverage = round(available_core / len(EXPECTED_CORE_SOURCES), 2)

        # 1. Market Activity (20%): 24h volume + 1h volume acceleration
        vol24 = m.volume_h24_usd if math.isfinite(m.volume_h24_usd) and m.volume_h24_usd >= 0 else 0.0
        vol_accel = m.volume_acceleration_ratio
        if vol24 <= 0 and m.volume_h1_usd <= 0:
            ma_raw = 0.0
            ma_avail = False
            ma_status = "unavailable"
            ma_rationale = "No positive 24h or 1h DEX volume reported for this pool."
        else:
            # Log-scaled 24h volume score (capped at 65 pts so volume alone never dominates)
            vol_score = min(65.0, max(0.0, (math.log10(max(vol24, 1.0)) - 2.0) * 16.0))
            if vol_accel is not None and math.isfinite(vol_accel):
                if 1.2 <= vol_accel <= 8.0:
                    accel_score = min(35.0, (vol_accel / 4.0) * 35.0)
                elif vol_accel > 8.0:
                    # Extreme sudden spike could be inorganic pump/churn -> cap bonus
                    accel_score = 22.0
                else:
                    accel_score = max(5.0, vol_accel * 15.0)
                ma_rationale = (
                    f"24h volume ${vol24:,.0f}; 1h pace is {vol_accel:.2f}x the 24h hourly average "
                    "(high volume alone never implies safety)."
                )
            else:
                accel_score = 0.0
                ma_rationale = f"24h volume ${vol24:,.0f}; 1h volume acceleration unavailable."
            ma_raw = round(min(100.0, vol_score + accel_score), 1)
            ma_avail = True
            ma_status = "measured" if vol_accel is not None else "partial"

        # 2. Liquidity Quality (20%): reserve depth + healthy volume-to-liquidity ratio
        liq = m.liquidity_usd if math.isfinite(m.liquidity_usd) and m.liquidity_usd >= 0 else 0.0
        v2l = m.volume_to_liquidity_24h if math.isfinite(m.volume_to_liquidity_24h) else 0.0
        if liq <= 0:
            lq_raw = 0.0
            lq_avail = False
            lq_status = "unavailable"
            lq_rationale = "Pool liquidity is $0 or unavailable."
        else:
            depth_pts = min(70.0, max(0.0, (math.log10(max(liq, 1.0)) - 3.0) * 23.0))
            if v2l > 60.0:
                churn_pts = 0.0
                churn_note = f"extreme {v2l:.1f}x vol/liq churn penalty"
            elif v2l > 25.0:
                churn_pts = 12.0
                churn_note = f"elevated {v2l:.1f}x vol/liq ratio"
            elif v2l >= 0.2:
                churn_pts = 30.0
                churn_note = f"healthy {v2l:.1f}x vol/liq turnover"
            else:
                churn_pts = 15.0
                churn_note = f"low {v2l:.2f}x vol/liq turnover"
            lq_raw = round(min(100.0, depth_pts + churn_pts), 1)
            lq_avail = True
            lq_status = "measured"
            lq_rationale = f"Pool reserve ${liq:,.0f} with {churn_note}."

        # 3. Holder Dynamics (15%): holder count + 7d holder growth (missing data never positive!)
        info_missing = "token_info" in missing
        chart_missing = "holders_chart" in missing or m.holders_7d_delta_pct is None
        if info_missing and chart_missing:
            hd_raw = 0.0
            hd_avail = False
            hd_status = "unavailable"
            hd_rationale = "Holder count and 7-day holder chart are unavailable (scored 0, not positive)."
        else:
            count_pts = 0.0
            if not info_missing and m.holder_count > 0:
                count_pts = min(55.0, max(0.0, (math.log10(max(m.holder_count, 1)) - 1.0) * 18.0))
            delta_pts = 0.0
            delta_note = "7d holder delta unavailable"
            if m.holders_7d_delta_pct is not None and math.isfinite(m.holders_7d_delta_pct):
                delta = m.holders_7d_delta_pct
                if delta >= 15.0:
                    delta_pts = 45.0
                elif delta > 0.0:
                    delta_pts = 20.0 + (delta / 15.0) * 25.0
                elif delta >= -5.0:
                    delta_pts = 15.0
                elif delta >= -15.0:
                    delta_pts = 5.0
                else:
                    delta_pts = 0.0
                delta_note = f"7d holder change {delta:+.1f}%"
            hd_raw = round(min(100.0, count_pts + delta_pts), 1)
            hd_avail = not info_missing
            hd_status = "measured" if (not info_missing and not chart_missing) else "partial"
            hd_rationale = (
                f"{m.holder_count:,} reported holders; {delta_note}."
                if not info_missing
                else f"Holder count unavailable; {delta_note}."
            )

        # 4. Wallet Distribution (15%): non-LP holder concentration (LP custody excluded)
        holders_missing = "top_holders" in missing
        if holders_missing:
            wd_raw = 0.0
            wd_avail = False
            wd_status = "unavailable"
            wd_rationale = "Top-holder distribution unavailable (scored 0; never assumed decentralized)."
        else:
            eff_top10 = m.non_lp_top_10_pct if m.non_lp_top_10_pct > 0 else m.top_10_holder_pct
            single_max = m.largest_non_lp_holder_pct
            # Lower concentration => higher score
            top10_pts = max(0.0, min(65.0, (1.0 - (eff_top10 / 70.0)) * 65.0))
            single_pts = max(0.0, min(35.0, (1.0 - (single_max / 30.0)) * 35.0))
            wd_raw = round(min(100.0, top10_pts + single_pts), 1)
            wd_avail = True
            wd_status = "measured"
            wd_rationale = (
                f"Non-LP top-10 hold {eff_top10:.1f}% (largest non-LP wallet {single_max:.1f}%; "
                "labeled LP vaults excluded)."
            )

        # 5. Trading Behavior (15%): buy/sell balance, low anomalies, bounded 1m volatility, no heavy sell-only dump
        trades_missing = "recent_trades" in missing
        traders_missing = "top_traders" in missing
        ohlcv_missing = "ohlcv_1m" in missing
        if trades_missing and traders_missing and ohlcv_missing:
            tb_raw = 0.0
            tb_avail = False
            tb_status = "unavailable"
            tb_rationale = "Trades, top traders, and 1m OHLCV are all unavailable (scored 0)."
        else:
            tb_score = 100.0
            notes: list[str] = []
            if not trades_missing:
                if m.anomalous_trade_pct > 25.0:
                    tb_score -= 45.0
                elif m.anomalous_trade_pct > 10.0:
                    tb_score -= 25.0
                elif m.anomalous_trade_pct > 0.0:
                    tb_score -= 8.0
                notes.append(f"{m.anomalous_trade_pct:.1f}% anomalous trades")
            else:
                tb_score -= 20.0
                notes.append("recent trades unavailable")

            if not traders_missing:
                if m.zero_cost_dump_total_usd >= 25_000.0:
                    tb_score -= 45.0
                elif m.zero_cost_dump_total_usd > 0.0:
                    tb_score -= 20.0
                notes.append(f"${m.zero_cost_dump_total_usd:,.0f} sell-only top-trader flow")
            else:
                tb_score -= 20.0
                notes.append("top traders unavailable")

            if not ohlcv_missing:
                if m.ohlcv_1m_volatility_pct > 25.0:
                    tb_score -= 25.0
                elif m.ohlcv_1m_volatility_pct > 10.0:
                    tb_score -= 10.0
                notes.append(f"{m.ohlcv_1m_volatility_pct:.1f}% 1m swing")
            else:
                tb_score -= 15.0
                notes.append("1m OHLCV unavailable")

            # Severe buy/sell imbalance check (h1)
            total_tx_h1 = m.buys_h1 + m.sells_h1
            if total_tx_h1 >= 10:
                buy_share = m.buys_h1 / total_tx_h1
                if buy_share < 0.25 or buy_share > 0.90:
                    tb_score -= 12.0
                    notes.append(f"skewed 1h flow ({m.buys_h1}B/{m.sells_h1}S)")

            tb_raw = round(max(0.0, min(100.0, tb_score)), 1)
            tb_avail = True
            tb_status = (
                "measured" if (not trades_missing and not traders_missing and not ohlcv_missing) else "partial"
            )
            tb_rationale = "; ".join(notes).capitalize() + "."

        # 6. Data Reliability (15%): source coverage, freshness, verified authorities
        dr_score = evidence_coverage * 60.0
        if d.freshness_status == "fresh":
            dr_score += 25.0
        elif d.freshness_status == "stale":
            dr_score += 5.0
        # unknown freshness -> +0
        if d.mint_authority_status != "unknown" and d.freeze_authority_status != "unknown":
            dr_score += 15.0
        elif d.mint_authority_status != "unknown" or d.freeze_authority_status != "unknown":
            dr_score += 7.0
        dr_raw = round(max(0.0, min(100.0, dr_score)), 1)
        dr_avail = len(d.receipts) > 0
        dr_status = "measured" if d.freshness_status == "fresh" and evidence_coverage >= 0.8 else "partial"
        dr_rationale = (
            f"{available_core}/{len(EXPECTED_CORE_SOURCES)} CoinGecko datasets available "
            f"({int(evidence_coverage * 100)}% coverage); freshness={d.freshness_status}."
        )

        dimensions = [
            OpportunityDimensionScore(
                dimension="market_activity",
                label="Market Activity",
                weight_pct=w.market_activity,
                raw_score=ma_raw,
                weighted_points=round(ma_raw * (w.market_activity / 100.0), 2),
                data_available=ma_avail,
                status=ma_status,
                rationale=ma_rationale,
            ),
            OpportunityDimensionScore(
                dimension="liquidity_quality",
                label="Liquidity Quality",
                weight_pct=w.liquidity_quality,
                raw_score=lq_raw,
                weighted_points=round(lq_raw * (w.liquidity_quality / 100.0), 2),
                data_available=lq_avail,
                status=lq_status,
                rationale=lq_rationale,
            ),
            OpportunityDimensionScore(
                dimension="holder_dynamics",
                label="Holder Dynamics",
                weight_pct=w.holder_dynamics,
                raw_score=hd_raw,
                weighted_points=round(hd_raw * (w.holder_dynamics / 100.0), 2),
                data_available=hd_avail,
                status=hd_status,
                rationale=hd_rationale,
            ),
            OpportunityDimensionScore(
                dimension="wallet_distribution",
                label="Wallet Distribution",
                weight_pct=w.wallet_distribution,
                raw_score=wd_raw,
                weighted_points=round(wd_raw * (w.wallet_distribution / 100.0), 2),
                data_available=wd_avail,
                status=wd_status,
                rationale=wd_rationale,
            ),
            OpportunityDimensionScore(
                dimension="trading_behavior",
                label="Trading Behavior",
                weight_pct=w.trading_behavior,
                raw_score=tb_raw,
                weighted_points=round(tb_raw * (w.trading_behavior / 100.0), 2),
                data_available=tb_avail,
                status=tb_status,
                rationale=tb_rationale,
            ),
            OpportunityDimensionScore(
                dimension="data_reliability",
                label="Data Reliability",
                weight_pct=w.data_reliability,
                raw_score=dr_raw,
                weighted_points=round(dr_raw * (w.data_reliability / 100.0), 2),
                data_available=dr_avail,
                status=dr_status,
                rationale=dr_rationale,
            ),
        ]

        opportunity_score = round(sum(dim.weighted_points for dim in dimensions), 1)

        # Compute matched discovery filters
        matched_filters: list[str] = []
        is_new_pool = (
            "new_pools" in (d.pool_source_endpoint or "")
            or (m.pool_age_hours is not None and m.pool_age_hours <= 72.0)
        )
        if is_new_pool:
            matched_filters.append(RadarFilter.NEW_POOLS.value)

        if "trending_pools" in (d.pool_source_endpoint or ""):
            matched_filters.append(RadarFilter.TRENDING_POOLS.value)

        if liq >= 100_000.0:
            matched_filters.append(RadarFilter.HIGH_LIQUIDITY.value)

        if vol_accel is not None and vol_accel >= 1.5 and m.volume_h1_usd >= 5_000.0:
            matched_filters.append(RadarFilter.VOLUME_ACCELERATION.value)

        is_suspicious = (
            d.verdict == Verdict.BLOCK
            or bool(d.hard_block_reasons)
            or d.mint_authority_active
            or d.freeze_authority_active
            or str(d.is_honeypot).lower() in ("true", "yes", "1")
            or m.anomalous_trade_pct > 10.0
            or m.zero_cost_dump_total_usd > 0.0
        )
        if is_suspicious:
            matched_filters.append(RadarFilter.SUSPICIOUS_ACTIVITY.value)

        if m.holders_7d_delta_pct is not None and m.holders_7d_delta_pct > 0.0:
            matched_filters.append(RadarFilter.HOLDER_GROWTH.value)

        is_insufficient = (
            d.freshness_status != "fresh"
            or d.verdict == Verdict.UNKNOWN
            or (d.assessment is not None and d.assessment.verdict == "UNKNOWN")
            or len(d.data_missing_sources) > 0
            or evidence_coverage < 0.8
        )
        if is_insufficient:
            matched_filters.append(RadarFilter.INSUFFICIENT_DATA.value)

        # Research priority classification (never implies safety!)
        if d.verdict == Verdict.BLOCK or (is_suspicious and d.risk_tier in (RiskTier.HIGH, RiskTier.CRITICAL)):
            research_priority = "FLAGGED_HIGH_RISK"
        elif d.freshness_status != "fresh" or evidence_coverage < 0.5:
            research_priority = "INSUFFICIENT_DATA"
        elif opportunity_score >= 70.0 and d.verdict == Verdict.ALLOW:
            research_priority = "HIGH_PRIORITY"
        elif opportunity_score >= 45.0:
            research_priority = "MODERATE_PRIORITY"
        else:
            research_priority = "LOW_PRIORITY"

        signals = RadarSignals(
            liquidity_usd=m.liquidity_usd,
            volume_h1_usd=m.volume_h1_usd,
            volume_h24_usd=m.volume_h24_usd,
            volume_to_liquidity_24h=m.volume_to_liquidity_24h,
            volume_acceleration_ratio=m.volume_acceleration_ratio,
            pool_age_hours=m.pool_age_hours,
            pool_created_at=m.pool_created_at,
            price_usd=m.price_usd,
            price_change_h1_pct=m.price_change_h1_pct,
            price_change_h24_pct=m.price_change_h24_pct,
            ohlcv_1m_volatility_pct=None if ohlcv_missing else m.ohlcv_1m_volatility_pct,
            holder_count=None if info_missing else m.holder_count,
            holders_7d_delta_pct=m.holders_7d_delta_pct,
            non_lp_top_10_pct=None if holders_missing else m.non_lp_top_10_pct,
            largest_non_lp_holder_pct=None if holders_missing else m.largest_non_lp_holder_pct,
            buy_sell_ratio_h1=m.buy_sell_ratio_h1 if (m.buys_h1 + m.sells_h1) > 0 else None,
            buys_h1=m.buys_h1,
            sells_h1=m.sells_h1,
            anomalous_trade_pct=None if trades_missing else m.anomalous_trade_pct,
            sell_only_top_trader_usd=None if traders_missing else m.zero_cost_dump_total_usd,
            mint_authority_status=d.mint_authority_status,
            freeze_authority_status=d.freeze_authority_status,
            gt_score=None if info_missing else m.gt_score,
            evidence_coverage=evidence_coverage,
            freshness_status=d.freshness_status,
        )

        return RadarCandidate(
            token_address=d.token_address,
            pool_address=d.pool_address,
            name=d.name,
            symbol=d.symbol,
            image_url=d.image_url,
            dex=d.dex,
            pair_name=d.pair_name,
            market_cap_usd=m.market_cap_usd,
            fdv_usd=m.fdv_usd if m.fdv_usd > 0 else None,
            liquidity_usd=m.liquidity_usd,
            volume_h24_usd=m.volume_h24_usd,
            pool_age_hours=m.pool_age_hours,
            pool_created_at=m.pool_created_at,
            opportunity_score=opportunity_score,
            research_priority=research_priority,
            risk_verdict=d.verdict,
            risk_tier=d.risk_tier,
            safety_score=d.safety_score,
            hard_block_reasons=d.hard_block_reasons,
            matched_filters=matched_filters,
            dimensions=dimensions,
            signals=signals,
            source="CoinGecko Analyst API",
            source_endpoint=d.pool_source_endpoint or "/onchain/networks/solana/pools",
            last_updated_at=d.data_oldest_fetched_at or d.generated_at,
            freshness_status=d.freshness_status,
            data_missing_sources=d.data_missing_sources,
            data_stale_sources=d.data_stale_sources,
            report=report,
        )

    def build_radar_feed(
        self,
        reports: list[ScoutReport],
        *,
        active_filter: RadarFilter = RadarFilter.ALL,
        weights: OpportunityWeights | None = None,
    ) -> RadarFeedResponse:
        w = weights or self.weights
        scored = [self.score_candidate(r, weights=w) for r in reports]
        # Sort by research priority & opportunity score (higher opportunity first, but tie-break on liquidity)
        scored.sort(key=lambda c: (c.opportunity_score, c.liquidity_usd), reverse=True)

        counts: dict[str, int] = {f.value: 0 for f in RadarFilter}
        counts[RadarFilter.ALL.value] = len(scored)
        for cand in scored:
            for flt in cand.matched_filters:
                if flt in counts:
                    counts[flt] += 1

        if active_filter == RadarFilter.ALL:
            filtered = scored
        else:
            filtered = [c for c in scored if active_filter.value in c.matched_filters]

        return RadarFeedResponse(
            generated_at=datetime.now(UTC),
            applied_filter=active_filter.value,
            total_scanned=len(scored),
            returned_count=len(filtered),
            filter_counts=counts,
            weights=w,
            methodology_note=self.METHODOLOGY_NOTE,
            candidates=filtered,
        )

