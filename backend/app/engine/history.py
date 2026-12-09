"""Phase 6 (Section 7): Historical Forensics & Risk Timeline backed by genuine SQLite snapshots.

Strict honesty rules:
- NEVER fabricates past observations or pretends a single newly collected snapshot is historical.
- Clearly labels every observation as `HISTORICAL_OBSERVATION`, `CURRENT_LIVE_OBSERVATION`,
  or `SIMULATED_TEST_FIXTURE`.
- Tracks real deltas across liquidity, 24h volume, price volatility, holder count,
  non-LP whale concentration, findings changes, and verdict transitions.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.engine.forensics import ForensicDossier
from app.storage import TailGuardStore


class TimelinePoint(BaseModel):
    id: int
    token_mint: str
    pool_address: str
    symbol: str
    captured_at: str
    observation_label: str  # "HISTORICAL_OBSERVATION" | "CURRENT_LIVE_OBSERVATION" | "SIMULATED_TEST_FIXTURE"
    liquidity_usd: float
    volume_h24_usd: float
    price_usd: float
    volatility_1m_pct: float
    holder_count: int
    non_lp_top10_pct: float
    safety_score: int
    verdict: str
    risk_tier: str
    dossier_hash: str
    findings: list[str] = Field(default_factory=list)


class VerdictTransition(BaseModel):
    from_verdict: str
    to_verdict: str
    at_timestamp: str
    liquidity_delta_usd: float
    new_findings: list[str] = Field(default_factory=list)
    resolved_findings: list[str] = Field(default_factory=list)


class TimelineDeltas(BaseModel):
    liquidity_delta_usd: float
    liquidity_delta_pct: float | None = None
    volume_24h_delta_usd: float
    volatility_1m_delta_pct: float
    holder_count_delta: int
    non_lp_top10_delta_pct: float
    safety_score_delta: int
    new_findings: list[str] = Field(default_factory=list)
    resolved_findings: list[str] = Field(default_factory=list)


class HistoricalRiskTimeline(BaseModel):
    token_mint: str
    snapshot_count: int
    has_historical_comparison: bool
    persistence_mode: str
    honesty_note: str
    points: list[TimelinePoint] = Field(default_factory=list)
    verdict_transitions: list[VerdictTransition] = Field(default_factory=list)
    latest_deltas: TimelineDeltas | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def record_dossier_snapshot(
    store: TailGuardStore,
    dossier: ForensicDossier,
    *,
    observation_type: str = "live_observation",
) -> int:
    """Persist a genuine forensic snapshot into SQLite."""
    return store.record_snapshot(
        token_mint=dossier.token_address,
        pool_address=dossier.pool_address,
        symbol=dossier.symbol,
        captured_at=dossier.generated_at.isoformat(),
        observation_type=observation_type,
        liquidity_usd=dossier.metrics.liquidity_usd,
        volume_h24_usd=dossier.metrics.volume_h24_usd,
        price_usd=dossier.metrics.price_usd,
        volatility_1m_pct=dossier.metrics.ohlcv_1m_volatility_pct,
        holder_count=dossier.metrics.holder_count,
        non_lp_top10_pct=dossier.metrics.non_lp_top_10_pct,
        safety_score=dossier.safety_score,
        verdict=dossier.verdict.value,
        risk_tier=dossier.risk_tier.value,
        dossier_hash=dossier.dossier_hash,
        findings=[f.code for f in dossier.flags],
    )


def build_historical_timeline(
    store: TailGuardStore,
    token_mint: str,
    *,
    limit: int = 30,
) -> HistoricalRiskTimeline:
    raw_rows: list[dict[str, Any]] = store.get_snapshots(token_mint, limit=limit)
    total = len(raw_rows)

    points: list[TimelinePoint] = []
    for idx, row in enumerate(raw_rows):
        raw_obs = str(row.get("observation_type") or "live_observation")
        if raw_obs == "simulated_fixture":
            label = "SIMULATED_TEST_FIXTURE"
        elif idx == total - 1:
            label = "CURRENT_LIVE_OBSERVATION"
        else:
            label = "HISTORICAL_OBSERVATION"

        points.append(
            TimelinePoint(
                id=int(row["id"]),
                token_mint=str(row["token_mint"]),
                pool_address=str(row["pool_address"]),
                symbol=str(row["symbol"]),
                captured_at=str(row["captured_at"]),
                observation_label=label,
                liquidity_usd=float(row["liquidity_usd"]),
                volume_h24_usd=float(row["volume_h24_usd"]),
                price_usd=float(row["price_usd"]),
                volatility_1m_pct=float(row["volatility_1m_pct"]),
                holder_count=int(row["holder_count"]),
                non_lp_top10_pct=float(row["non_lp_top10_pct"]),
                safety_score=int(row["safety_score"]),
                verdict=str(row["verdict"]),
                risk_tier=str(row["risk_tier"]),
                dossier_hash=str(row["dossier_hash"]),
                findings=list(row.get("findings") or []),
            )
        )

    transitions: list[VerdictTransition] = []
    for i in range(1, len(points)):
        prev = points[i - 1]
        curr = points[i]
        if prev.verdict != curr.verdict:
            prev_set = set(prev.findings)
            curr_set = set(curr.findings)
            transitions.append(
                VerdictTransition(
                    from_verdict=prev.verdict,
                    to_verdict=curr.verdict,
                    at_timestamp=curr.captured_at,
                    liquidity_delta_usd=round(curr.liquidity_usd - prev.liquidity_usd, 2),
                    new_findings=sorted(curr_set - prev_set),
                    resolved_findings=sorted(prev_set - curr_set),
                )
            )

    latest_deltas: TimelineDeltas | None = None
    if len(points) >= 2:
        prev = points[-2]
        curr = points[-1]
        liq_delta = round(curr.liquidity_usd - prev.liquidity_usd, 2)
        liq_delta_pct = (
            round((liq_delta / prev.liquidity_usd) * 100.0, 2)
            if prev.liquidity_usd > 0
            else None
        )
        prev_set = set(prev.findings)
        curr_set = set(curr.findings)
        latest_deltas = TimelineDeltas(
            liquidity_delta_usd=liq_delta,
            liquidity_delta_pct=liq_delta_pct,
            volume_24h_delta_usd=round(curr.volume_h24_usd - prev.volume_h24_usd, 2),
            volatility_1m_delta_pct=round(curr.volatility_1m_pct - prev.volatility_1m_pct, 2),
            holder_count_delta=curr.holder_count - prev.holder_count,
            non_lp_top10_delta_pct=round(curr.non_lp_top10_pct - prev.non_lp_top10_pct, 2),
            safety_score_delta=curr.safety_score - prev.safety_score,
            new_findings=sorted(curr_set - prev_set),
            resolved_findings=sorted(prev_set - curr_set),
        )

    if total == 0:
        note = (
            "No snapshots recorded yet for this token. TailGuard never fabricates historical observations; "
            "run live inspections over time to accumulate genuine risk history."
        )
    elif total == 1:
        note = (
            "1 current live observation recorded. A newly collected snapshot is not historical; "
            "run another live inspection later to compare real changes."
        )
    else:
        note = (
            f"Comparing {total - 1} genuine historical observation(s) against the latest live observation "
            f"(store: {store.persistence_mode})."
        )

    return HistoricalRiskTimeline(
        token_mint=token_mint,
        snapshot_count=total,
        has_historical_comparison=(total >= 2),
        persistence_mode=store.persistence_mode,
        honesty_note=note,
        points=points,
        verdict_transitions=transitions,
        latest_deltas=latest_deltas,
    )

