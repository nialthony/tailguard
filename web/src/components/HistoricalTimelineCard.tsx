"use client";

import { useCallback, useEffect, useState } from "react";
import {
  HistoricalRiskTimeline,
  fmtTimestamp,
  fmtUsd,
  humanizeCode,
  tailguardApi,
} from "@/lib/api";

interface HistoricalTimelineCardProps {
  tokenAddress: string;
  symbol: string;
  dossierHash?: string;
  onCaptureLiveSnapshot?: () => Promise<void> | void;
  capturing?: boolean;
}

function verdictBadgeClass(verdict: string): string {
  switch (verdict) {
    case "ALLOW":
      return "bg-[#14F195]/10 text-[#14F195]";
    case "CAUTION":
    case "WARN":
      return "bg-[#F59E0B]/12 text-[#F59E0B]";
    case "UNKNOWN":
      return "bg-[#1e2025] text-[#c9cdd4]";
    default:
      return "bg-[#FF5C7A]/12 text-[#FF5C7A]";
  }
}

function observationBadgeClass(label: string): string {
  if (label === "CURRENT_LIVE_OBSERVATION") {
    return "text-[#14F195]";
  }
  if (label === "SIMULATED_TEST_FIXTURE") {
    return "text-[#F59E0B]";
  }
  return "text-[#8a919e]";
}

export function HistoricalTimelineCard({
  tokenAddress,
  symbol,
  dossierHash,
  onCaptureLiveSnapshot,
  capturing = false,
}: HistoricalTimelineCardProps) {
  const [timeline, setTimeline] = useState<HistoricalRiskTimeline | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    if (!tokenAddress) return;
    setLoading(true);
    setError(null);
    try {
      const data = await tailguardApi.getTokenHistory(tokenAddress, 20);
      setTimeline(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load forensic history.");
    } finally {
      setLoading(false);
    }
  }, [tokenAddress]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory, dossierHash]);

  const handleCapture = async () => {
    if (onCaptureLiveSnapshot) {
      await onCaptureLiveSnapshot();
    }
    await loadHistory();
  };

  return (
    <div className="rounded-2xl bg-[#111215] p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h3 className="text-sm font-medium text-white">
              Historical Risk Timeline ({symbol})
            </h3>
            {timeline && (
              <span className="font-data text-[11px] text-[#7a818e]">
                {timeline.snapshot_count} snapshot{timeline.snapshot_count === 1 ? "" : "s"}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs leading-relaxed text-[#8a919e]">
            Persisted snapshots tracking liquidity, volume, holders, whale concentration, and verdict transitions over time.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onCaptureLiveSnapshot && (
            <button
              type="button"
              onClick={handleCapture}
              disabled={capturing || loading}
              className="min-h-[34px] rounded-lg bg-[#14F195]/15 px-3 py-1.5 text-xs font-medium text-[#14F195] transition hover:bg-[#14F195]/25 disabled:opacity-50"
            >
              {capturing ? "Capturing..." : "Capture snapshot"}
            </button>
          )}
          <button
            type="button"
            onClick={loadHistory}
            disabled={loading}
            className="min-h-[34px] rounded-lg bg-[#17181c] px-3 py-1.5 text-xs font-medium text-[#c9cdd4] transition hover:bg-[#282b31] hover:text-white disabled:opacity-50"
          >
            {loading ? "Loading..." : "Refresh"}
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-3 rounded-xl border border-[#F43F5E]/35 bg-[#2A1219] px-3 py-2 text-xs text-[#FDA4AF]"
        >
          {error}
        </div>
      )}

      {timeline && (
        <div className="mt-4 space-y-4">
          <div className="rounded-xl bg-[#17181c] px-3.5 py-2.5 text-xs leading-relaxed text-[#c9cdd4]">
            {timeline.honesty_note}
          </div>

          {timeline.latest_deltas && (
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div className="rounded-xl bg-[#17181c] p-3">
                <div className="text-[11px] text-[#8a919e]">Liquidity Delta</div>
                <div
                  className={`mt-1 font-data text-xs font-semibold ${
                    timeline.latest_deltas.liquidity_delta_usd < 0
                      ? "text-[#FF5C7A]"
                      : timeline.latest_deltas.liquidity_delta_usd > 0
                      ? "text-[#14F195]"
                      : "text-white"
                  }`}
                >
                  {timeline.latest_deltas.liquidity_delta_usd >= 0 ? "+" : ""}
                  {fmtUsd(timeline.latest_deltas.liquidity_delta_usd, true)}
                  {timeline.latest_deltas.liquidity_delta_pct !== null &&
                  timeline.latest_deltas.liquidity_delta_pct !== undefined
                    ? ` (${timeline.latest_deltas.liquidity_delta_pct >= 0 ? "+" : ""}${timeline.latest_deltas.liquidity_delta_pct}%)`
                    : ""}
                </div>
              </div>

              <div className="rounded-xl bg-[#17181c] p-3">
                <div className="text-[11px] text-[#8a919e]">Holder Delta</div>
                <div className="mt-1 font-data text-xs font-semibold text-white">
                  {timeline.latest_deltas.holder_count_delta >= 0 ? "+" : ""}
                  {timeline.latest_deltas.holder_count_delta}
                </div>
              </div>

              <div className="rounded-xl bg-[#17181c] p-3">
                <div className="text-[11px] text-[#8a919e]">Non-LP Top 10 Delta</div>
                <div
                  className={`mt-1 font-data text-xs font-semibold ${
                    timeline.latest_deltas.non_lp_top10_delta_pct > 0
                      ? "text-[#F59E0B]"
                      : "text-white"
                  }`}
                >
                  {timeline.latest_deltas.non_lp_top10_delta_pct >= 0 ? "+" : ""}
                  {timeline.latest_deltas.non_lp_top10_delta_pct}%
                </div>
              </div>

              <div className="rounded-xl bg-[#17181c] p-3">
                <div className="text-[11px] text-[#8a919e]">Safety Score Delta</div>
                <div
                  className={`mt-1 font-data text-xs font-semibold ${
                    timeline.latest_deltas.safety_score_delta < 0
                      ? "text-[#FF5C7A]"
                      : timeline.latest_deltas.safety_score_delta > 0
                      ? "text-[#14F195]"
                      : "text-white"
                  }`}
                >
                  {timeline.latest_deltas.safety_score_delta >= 0 ? "+" : ""}
                  {timeline.latest_deltas.safety_score_delta} pts
                </div>
              </div>
            </div>
          )}

          {timeline.verdict_transitions.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-semibold text-[#FCD34D]">
                Observed Verdict Transitions ({timeline.verdict_transitions.length})
              </div>
              {timeline.verdict_transitions.map((t, idx) => (
                <div
                  key={`${t.at_timestamp}-${idx}`}
                  className="rounded-xl border border-[#F59E0B]/35 bg-[#271E0F]/50 px-3.5 py-2.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 font-data">
                    <span className="font-semibold text-white">
                      {t.from_verdict} -&gt; {t.to_verdict}
                    </span>
                    <span className="text-[11px] text-[#8E98AD]">
                      {fmtTimestamp(t.at_timestamp)}
                    </span>
                  </div>
                  {t.new_findings.length > 0 && (
                    <div className="mt-1 text-[11px] text-[#FDA4AF]">
                      New risks: {t.new_findings.map((c) => humanizeCode(c)).join(", ")}
                    </div>
                  )}
                  {t.resolved_findings.length > 0 && (
                    <div className="mt-0.5 text-[11px] text-[#14F195]">
                      Cleared: {t.resolved_findings.map((c) => humanizeCode(c)).join(", ")}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {timeline.points.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium text-[#8E98AD]">
                Recorded Observations (oldest to newest)
              </div>
              <div className="max-h-[260px] space-y-2 overflow-y-auto pr-1">
                {timeline.points.map((pt) => (
                  <div
                    key={pt.id}
                    className="rounded-xl bg-[#17181c] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <span
                          className={`font-data text-[10px] font-medium ${observationBadgeClass(
                            pt.observation_label
                          )}`}
                        >
                          {pt.observation_label}
                        </span>
                        <span
                          className={`rounded-md px-2 py-0.5 font-data text-[10px] font-semibold ${verdictBadgeClass(
                            pt.verdict
                          )}`}
                        >
                          {pt.verdict} ({pt.safety_score}/100)
                        </span>
                      </div>
                      <span className="font-data text-[11px] text-[#7a818e]">
                        {fmtTimestamp(pt.captured_at)}
                      </span>
                    </div>

                    <div className="mt-2 grid grid-cols-2 gap-2 font-data text-[11px] text-[#CBD5E1] sm:grid-cols-4">
                      <div>Liq: {fmtUsd(pt.liquidity_usd, true)}</div>
                      <div>Vol 24h: {fmtUsd(pt.volume_h24_usd, true)}</div>
                      <div>Holders: {pt.holder_count.toLocaleString()}</div>
                      <div>Top 10: {pt.non_lp_top10_pct.toFixed(1)}%</div>
                    </div>

                    {pt.findings.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {pt.findings.slice(0, 4).map((f) => (
                          <span
                            key={f}
                            className="rounded bg-[#121620] px-1.5 py-0.5 font-data text-[10px] text-[#8E98AD]"
                          >
                            {humanizeCode(f)}
                          </span>
                        ))}
                        {pt.findings.length > 4 && (
                          <span className="font-data text-[10px] text-[#8E98AD]">
                            +{pt.findings.length - 4} more
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

