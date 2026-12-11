"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDownIcon, ExternalLinkIcon, RefreshIcon } from "@/components/Icons";
import { McpConsoleCard } from "@/components/McpConsoleCard";
import { TokenAvatar } from "@/components/TokenAvatar";
import {
  fmtTimestamp,
  fmtUsd,
  OpportunityWeights,
  RadarCandidate,
  RadarFeedResponse,
  RadarFilterId,
  ScoutReport,
  shortAddr,
  tailguardApi,
  Verdict,
  WalletPnLResponse,
} from "@/lib/api";
import { solscanAccountUrl } from "@/lib/solanaWallet";

const DEFAULT_WEIGHTS: OpportunityWeights = {
  market_activity: 20,
  liquidity_quality: 20,
  holder_dynamics: 15,
  wallet_distribution: 15,
  trading_behavior: 15,
  data_reliability: 15,
};

const FILTER_OPTIONS: { id: RadarFilterId; label: string }[] = [
  { id: "all", label: "All Scanned" },
  { id: "new_pools", label: "New Pools" },
  { id: "trending_pools", label: "Trending Pools" },
  { id: "high_liquidity", label: "High Liquidity" },
  { id: "volume_acceleration", label: "Volume Acceleration" },
  { id: "suspicious_activity", label: "Suspicious Activity" },
  { id: "holder_growth", label: "Holder Growth" },
  { id: "insufficient_data", label: "Insufficient Data" },
];

const VERDICT_STYLE: Record<Verdict, string> = {
  ALLOW: "border-[#14F195]/30 bg-[#0F2A21] text-[#14F195]",
  CAUTION: "border-[#F59E0B]/35 bg-[#271E0F] text-[#FCD34D]",
  BLOCK: "border-[#F43F5E]/35 bg-[#2A1219] text-[#FDA4AF]",
  UNKNOWN: "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]",
};

const INTERVAL_OPTIONS: { seconds: number; label: string }[] = [
  { seconds: 15, label: "15s" },
  { seconds: 30, label: "30s" },
  { seconds: 60, label: "60s" },
  { seconds: 0, label: "Paused" },
];

const BATCH_SIZE_OPTIONS = [12, 18, 24] as const;
const MAX_ACCUMULATED_POOLS = 60;
const MAX_RADAR_PAGES = 5;
const NEW_BADGE_TTL_MS = 45_000;

const SAMPLE_SOLANA_WALLET = "AgmLJBMDCqWynYnQiPCuj9ewsNNsBJXyzoUhD9LJzN51";

function fmtPoolAge(hours: number | null | undefined): string {
  if (typeof hours !== "number" || !Number.isFinite(hours)) return "Unavailable";
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m`;
  if (hours < 48) return `${hours.toFixed(1)}h`;
  return `${Math.round(hours / 24)}d`;
}

function fmtPriority(priority: string): { label: string; cls: string } {
  switch (priority) {
    case "HIGH_PRIORITY":
      return { label: "High research priority", cls: "text-[#14F195]" };
    case "MODERATE_PRIORITY":
      return { label: "Moderate priority", cls: "text-[#CBD5E1]" };
    case "FLAGGED_HIGH_RISK":
      return { label: "Flagged high risk", cls: "text-[#FDA4AF]" };
    case "INSUFFICIENT_DATA":
      return { label: "Insufficient data", cls: "text-[#FCD34D]" };
    default:
      return { label: "Low priority", cls: "text-[#8E98AD]" };
  }
}

interface IntelligenceRadarTabProps {
  onSelectForInvestigation: (report: ScoutReport) => void;
}

export function IntelligenceRadarTab({ onSelectForInvestigation }: IntelligenceRadarTabProps) {
  const [activeFilter, setActiveFilter] = useState<RadarFilterId>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [weights, setWeights] = useState<OpportunityWeights>(DEFAULT_WEIGHTS);
  const [draftWeights, setDraftWeights] = useState<OpportunityWeights>(DEFAULT_WEIGHTS);
  const [showWeights, setShowWeights] = useState(false);

  // Live streaming & multi-page accumulation state
  const [intervalSec, setIntervalSec] = useState<number>(30);
  const [batchLimit, setBatchLimit] = useState<number>(12);
  const [loadedPage, setLoadedPage] = useState<number>(1);
  const [countdownSec, setCountdownSec] = useState<number>(30);
  const [tabVisible, setTabVisible] = useState<boolean>(true);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);
  const [syncCycleCount, setSyncCycleCount] = useState<number>(0);

  // Accumulated live candidates map (keyed by token_address so Vercel cold starts never shrink the list)
  const [candidateMap, setCandidateMap] = useState<Record<string, RadarCandidate>>({});
  const [newTokenSeenAt, setNewTokenSeenAt] = useState<Record<string, number>>({});
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [radarMeta, setRadarMeta] = useState<Pick<
    RadarFeedResponse,
    "generated_at" | "methodology_note" | "attribution"
  > | null>(null);

  const [initialLoading, setInitialLoading] = useState<boolean>(true);
  const [syncing, setSyncing] = useState<boolean>(false);
  const [loadingMore, setLoadingMore] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedPool, setExpandedPool] = useState<string | null>(null);

  // Secondary research tools (CoinGecko MCP + Wallet PnL) kept collapsible
  const [showTools, setShowTools] = useState(false);
  const [walletInput, setWalletInput] = useState(SAMPLE_SOLANA_WALLET);
  const [walletData, setWalletData] = useState<WalletPnLResponse | null>(null);
  const [loadingWallet, setLoadingWallet] = useState(false);
  const [walletError, setWalletError] = useState<string | null>(null);

  const inFlightRef = useRef<boolean>(false);
  const autoPageCursorRef = useRef<number>(1);
  const hasSeededRef = useRef<boolean>(false);

  const fetchBatch = useCallback(
    async (opts: {
      page?: number;
      refresh?: boolean;
      limit?: number;
      customWeights?: OpportunityWeights;
      replaceAll?: boolean;
      mode?: "initial" | "auto" | "manual" | "load_more";
    }) => {
      if (inFlightRef.current && opts.mode === "auto") return;
      inFlightRef.current = true;
      const mode = opts.mode ?? "manual";
      if (mode === "load_more") {
        setLoadingMore(true);
      } else {
        setSyncing(true);
      }
      setError(null);

      try {
        const res = await tailguardApi.radarDiscover({
          filter: "all",
          refresh: opts.refresh ?? true,
          limit: opts.limit ?? batchLimit,
          page: opts.page ?? 1,
          accumulate: true,
          weights: opts.customWeights ?? weights,
        });

        const now = Date.now();
        setNowMs(now);
        setRadarMeta({
          generated_at: res.generated_at,
          methodology_note: res.methodology_note,
          attribution: res.attribution,
        });
        setLastSyncedAt(res.generated_at);
        setSyncCycleCount((c) => c + 1);

        setCandidateMap((prev) => {
          const base: Record<string, RadarCandidate> = opts.replaceAll ? {} : { ...prev };
          const newlyAdded: Record<string, number> = {};

          for (const cand of res.candidates) {
            if (!prev[cand.token_address] && hasSeededRef.current) {
              newlyAdded[cand.token_address] = now;
            }
            base[cand.token_address] = cand;
          }

          if (Object.keys(newlyAdded).length > 0) {
            setNewTokenSeenAt((old) => ({ ...old, ...newlyAdded }));
          }

          // Cap rolling map to MAX_ACCUMULATED_POOLS freshest / highest-priority entries
          const entries = Object.values(base);
          if (entries.length > MAX_ACCUMULATED_POOLS) {
            entries.sort((a, b) => {
              const ta = a.last_updated_at ? Date.parse(a.last_updated_at) : 0;
              const tb = b.last_updated_at ? Date.parse(b.last_updated_at) : 0;
              if (tb !== ta) return tb - ta;
              return b.opportunity_score - a.opportunity_score;
            });
            const trimmed: Record<string, RadarCandidate> = {};
            for (const item of entries.slice(0, MAX_ACCUMULATED_POOLS)) {
              trimmed[item.token_address] = item;
            }
            return trimmed;
          }
          return base;
        });

        hasSeededRef.current = true;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(
          err instanceof Error
            ? err.message
            : "Could not sync live CoinGecko Intelligence Radar."
        );
      } finally {
        inFlightRef.current = false;
        setInitialLoading(false);
        setSyncing(false);
        setLoadingMore(false);
      }
    },
    [batchLimit, weights]
  );

  // Initial load + re-score when custom weights change
  useEffect(() => {
    fetchBatch({
      page: 1,
      refresh: false,
      limit: batchLimit,
      customWeights: weights,
      replaceAll: hasSeededRef.current,
      mode: "initial",
    });
  }, [weights, batchLimit, fetchBatch]);

  // Pause auto-polling automatically when browser tab is hidden
  useEffect(() => {
    const onVisibility = () => setTabVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  // Countdown + auto-live polling loop (rotates page 1 -> 2 -> 1 to continuously expand & freshen live tokens)
  useEffect(() => {
    if (intervalSec <= 0 || !tabVisible) return;
    setCountdownSec(intervalSec);

    const ticker = setInterval(() => {
      setNowMs(Date.now());
      setCountdownSec((prev) => {
        if (prev <= 1) {
          // Alternate page 1 (newest/trending refresh) and page 2 (deeper long-tail discovery)
          const nextPage = autoPageCursorRef.current === 1 ? 2 : 1;
          autoPageCursorRef.current = nextPage;
          fetchBatch({
            page: nextPage,
            refresh: true,
            limit: batchLimit,
            customWeights: weights,
            mode: "auto",
          });
          setLoadedPage((p) => Math.max(p, nextPage));
          return intervalSec;
        }
        return prev - 1;
      });
    }, 1_000);

    return () => clearInterval(ticker);
  }, [intervalSec, tabVisible, batchLimit, weights, fetchBatch]);

  const handleLoadMore = async () => {
    const nextPage = Math.min(MAX_RADAR_PAGES, loadedPage + 1);
    setLoadedPage(nextPage);
    await fetchBatch({
      page: nextPage,
      refresh: true,
      limit: batchLimit,
      customWeights: weights,
      mode: "load_more",
    });
  };

  const handleManualRefresh = async () => {
    setCountdownSec(intervalSec > 0 ? intervalSec : 0);
    await fetchBatch({
      page: 1,
      refresh: true,
      limit: batchLimit,
      customWeights: weights,
      mode: "manual",
    });
  };

  // All accumulated candidates sorted by opportunity score & risk class
  const allCandidates = useMemo(() => {
    const list = Object.values(candidateMap);
    return list.sort((a, b) => {
      const aFlagged = a.research_priority === "FLAGGED_HIGH_RISK" ? 1 : 0;
      const bFlagged = b.research_priority === "FLAGGED_HIGH_RISK" ? 1 : 0;
      if (aFlagged !== bFlagged) return aFlagged - bFlagged;
      if (b.opportunity_score !== a.opportunity_score) {
        return b.opportunity_score - a.opportunity_score;
      }
      return b.volume_h24_usd - a.volume_h24_usd;
    });
  }, [candidateMap]);

  // Dynamic filter counts across the entire accumulated live dataset
  const filterCounts = useMemo(() => {
    const counts: Record<string, number> = { all: allCandidates.length };
    for (const opt of FILTER_OPTIONS) {
      if (opt.id === "all") continue;
      counts[opt.id] = allCandidates.filter((c) => c.matched_filters.includes(opt.id)).length;
    }
    return counts;
  }, [allCandidates]);

  // Active filter + live text search
  const candidates = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return allCandidates.filter((cand) => {
      if (activeFilter !== "all" && !cand.matched_filters.includes(activeFilter)) {
        return false;
      }
      if (!q) return true;
      return (
        cand.symbol.toLowerCase().includes(q) ||
        cand.name.toLowerCase().includes(q) ||
        cand.token_address.toLowerCase().includes(q) ||
        cand.dex.toLowerCase().includes(q)
      );
    });
  }, [allCandidates, activeFilter, searchQuery]);

  const draftSum =
    draftWeights.market_activity +
    draftWeights.liquidity_quality +
    draftWeights.holder_dynamics +
    draftWeights.wallet_distribution +
    draftWeights.trading_behavior +
    draftWeights.data_reliability;

  const applyDraftWeights = () => {
    if (draftSum !== 100) return;
    setWeights(draftWeights);
    setShowWeights(false);
  };

  const lookupWallet = async (addr?: string) => {
    const target = (addr ?? walletInput).trim();
    if (!target) return;
    setLoadingWallet(true);
    setWalletError(null);
    try {
      const res = await tailguardApi.walletPnl(target);
      setWalletData(res);
    } catch (err) {
      setWalletError(err instanceof Error ? err.message : "Wallet PnL lookup failed.");
    } finally {
      setLoadingWallet(false);
    }
  };

  const isLiveRunning = intervalSec > 0 && tabVisible;

  return (
    <div className="mx-auto w-full max-w-6xl min-w-0 space-y-6">
      {/* Header & Live Stream Controls */}
      <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="inline-flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-0.5 font-data text-[11px] font-semibold ${
                  isLiveRunning
                    ? "border-[#14F195]/35 bg-[#0F2A21] text-[#14F195]"
                    : "border-[#F59E0B]/35 bg-[#271E0F] text-[#FCD34D]"
                }`}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    isLiveRunning ? "animate-pulse bg-[#14F195]" : "bg-[#FCD34D]"
                  }`}
                />
                {syncing
                  ? "SYNCING LIVE..."
                  : isLiveRunning
                  ? `LIVE STREAM · Next sync ${countdownSec}s`
                  : "AUTO-SYNC PAUSED"}
              </span>
              <span className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-0.5 font-data text-[11px] text-[#CBD5E1]">
                {allCandidates.length} live Solana pools tracked (max {MAX_ACCUMULATED_POOLS})
              </span>
              <span className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-0.5 font-data text-[11px] text-[#8E98AD]">
                CoinGecko Analyst API
              </span>
            </div>
            <h1 className="mt-2.5 text-lg font-semibold tracking-tight text-white sm:text-xl">
              Long-Tail Intelligence Radar
            </h1>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed text-[#8E98AD] sm:text-sm">
              Continuously discovers live Solana trending and newly launched pools, merges new tokens automatically without manual refresh, and scores 6 evidence dimensions before an agent prepares any transaction.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowWeights((v) => !v)}
              className="min-h-[40px] rounded-xl border border-[#202738] bg-[#0C0F17] px-3.5 py-2 text-xs font-semibold text-[#CBD5E1] transition hover:border-[#2E374E] hover:text-white"
            >
              {showWeights ? "Hide weights" : "Configure weights"}
            </button>
            <button
              type="button"
              onClick={handleManualRefresh}
              disabled={syncing}
              className="inline-flex min-h-[40px] shrink-0 items-center gap-2 rounded-xl bg-[#14F195] px-4 py-2 text-xs font-bold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
            >
              <RefreshIcon className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Syncing..." : "Sync now"}
            </button>
          </div>
        </div>

        {/* Live Stream Toolbar: Interval, Batch Size, Instant Search */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#202738] bg-[#0C0F17] p-3">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-1.5">
              <span className="font-data text-[11px] text-[#8E98AD]">Auto-update:</span>
              <div className="inline-flex rounded-xl border border-[#202738] bg-[#121620] p-0.5">
                {INTERVAL_OPTIONS.map((opt) => (
                  <button
                    key={opt.seconds}
                    type="button"
                    onClick={() => {
                      setIntervalSec(opt.seconds);
                      if (opt.seconds > 0) setCountdownSec(opt.seconds);
                    }}
                    className={`rounded-lg px-2.5 py-1 font-data text-[11px] font-medium transition ${
                      intervalSec === opt.seconds
                        ? opt.seconds === 0
                          ? "bg-[#271E0F] text-[#FCD34D]"
                          : "bg-[#0F2A21] text-[#14F195]"
                        : "text-[#8E98AD] hover:text-white"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              <span className="font-data text-[11px] text-[#8E98AD]">Batch:</span>
              <div className="inline-flex rounded-xl border border-[#202738] bg-[#121620] p-0.5">
                {BATCH_SIZE_OPTIONS.map((size) => (
                  <button
                    key={size}
                    type="button"
                    onClick={() => setBatchLimit(size)}
                    className={`rounded-lg px-2 py-1 font-data text-[11px] font-medium transition ${
                      batchLimit === size
                        ? "bg-[#191F2E] text-white"
                        : "text-[#8E98AD] hover:text-white"
                    }`}
                  >
                    {size}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="flex min-w-0 flex-1 items-center justify-end gap-2 sm:max-w-xs">
            <label htmlFor="radar-search-input" className="sr-only">
              Filter live pools by symbol, name, mint, or DEX
            </label>
            <input
              id="radar-search-input"
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter symbol, mint, or DEX..."
              className="min-h-[34px] w-full min-w-0 rounded-xl border border-[#202738] bg-[#121620] px-3 py-1 font-data text-xs text-white placeholder:text-[#8E98AD] outline-none focus:border-[#14F195]"
            />
          </div>
        </div>

        {/* Configurable Opportunity Score Weights Drawer */}
        {showWeights && (
          <div className="mt-4 rounded-2xl border border-[#202738] bg-[#0C0F17] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-xs font-semibold text-white">
                  Configurable Opportunity Score Weights (Hypothesis Defaults)
                </div>
                <p className="mt-0.5 text-[11px] text-[#8E98AD]">
                  Weights prioritize research order only and do not predict returns. Total must equal 100%.
                </p>
              </div>
              <span
                className={`font-data text-xs font-semibold ${
                  draftSum === 100 ? "text-[#14F195]" : "text-[#FDA4AF]"
                }`}
              >
                Total: {draftSum}%
              </span>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {(
                [
                  ["market_activity", "Market Activity"],
                  ["liquidity_quality", "Liquidity Quality"],
                  ["holder_dynamics", "Holder Dynamics"],
                  ["wallet_distribution", "Wallet Dist."],
                  ["trading_behavior", "Trading Behavior"],
                  ["data_reliability", "Data Reliability"],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <label htmlFor={`radar-w-${key}`} className="block text-[11px] text-[#8E98AD]">
                    {label} (%)
                  </label>
                  <input
                    id={`radar-w-${key}`}
                    type="number"
                    min={0}
                    max={100}
                    value={draftWeights[key]}
                    onChange={(e) =>
                      setDraftWeights({
                        ...draftWeights,
                        [key]: Math.max(0, Math.min(100, Number(e.target.value) || 0)),
                      })
                    }
                    className="mt-1 min-h-[38px] w-full rounded-xl border border-[#202738] bg-[#121620] px-2.5 py-1.5 font-data text-xs text-white focus:border-[#14F195]"
                  />
                </div>
              ))}
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={applyDraftWeights}
                disabled={draftSum !== 100}
                className="min-h-[36px] rounded-xl bg-[#14F195] px-3.5 py-1.5 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:cursor-not-allowed disabled:opacity-40"
              >
                Apply weights
              </button>
              <button
                type="button"
                onClick={() => {
                  setDraftWeights(DEFAULT_WEIGHTS);
                  setWeights(DEFAULT_WEIGHTS);
                }}
                className="min-h-[36px] rounded-xl border border-[#202738] bg-[#121620] px-3.5 py-1.5 text-xs font-medium text-[#CBD5E1] hover:text-white"
              >
                Reset defaults (20/20/15/15/15/15)
              </button>
            </div>
          </div>
        )}

        {/* 7 Discovery Filters (instant client-side filter over full accumulated live feed) */}
        <div className="mt-4 flex flex-wrap gap-2" role="tablist" aria-label="Discovery filters">
          {FILTER_OPTIONS.map((opt) => {
            const count = filterCounts[opt.id] ?? 0;
            const selected = activeFilter === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveFilter(opt.id)}
                className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                  selected
                    ? "border-[#14F195] bg-[#0F2A21] text-[#14F195]"
                    : "border-[#202738] bg-[#0C0F17] text-[#CBD5E1] hover:border-[#2E374E] hover:text-white"
                }`}
              >
                <span>{opt.label}</span>
                <span className="rounded-md bg-[#121620] px-1.5 py-0.5 font-data text-[10px] text-[#8E98AD]">
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-2xl border border-[#F43F5E]/40 bg-[#2A1219] p-3.5 text-xs text-[#FDA4AF]"
          >
            {error}
          </div>
        )}

        {/* Mobile Stacked Cards (< md) */}
        <div className="mt-4 space-y-3 md:hidden">
          {candidates.map((cand) => {
            const prio = fmtPriority(cand.research_priority);
            const isExpanded = expandedPool === cand.pool_address;
            const isNew =
              newTokenSeenAt[cand.token_address] !== undefined &&
              nowMs - newTokenSeenAt[cand.token_address] < NEW_BADGE_TTL_MS;
            const mcapDisplay =
              cand.market_cap_usd != null
                ? fmtUsd(cand.market_cap_usd, true)
                : cand.fdv_usd != null
                ? `${fmtUsd(cand.fdv_usd, true)} FDV`
                : "Unavailable";

            return (
              <div
                key={cand.token_address}
                className={`rounded-2xl border bg-[#0C0F17] p-3.5 transition ${
                  isNew ? "border-[#14F195]/50" : "border-[#202738]"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <TokenAvatar src={cand.image_url} symbol={cand.symbol} size={32} />
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 truncate text-sm font-semibold text-white">
                        <span>{cand.symbol}</span>
                        {isNew && (
                          <span className="rounded bg-[#0F2A21] px-1.5 py-0.5 font-data text-[9px] font-bold text-[#14F195]">
                            NEW
                          </span>
                        )}
                        <span className="truncate font-normal text-[#8E98AD]">({cand.name})</span>
                      </div>
                      <div className="truncate font-data text-[11px] text-[#8E98AD]">
                        {shortAddr(cand.token_address)} · {cand.dex} · Age {fmtPoolAge(cand.pool_age_hours)}
                      </div>
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-lg border px-2 py-0.5 font-data text-[11px] font-semibold ${VERDICT_STYLE[cand.risk_verdict]}`}
                  >
                    {cand.risk_verdict}
                  </span>
                </div>

                <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-[#202738] pt-2.5 font-data text-xs">
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Opportunity Score</dt>
                    <dd className="font-semibold text-white">
                      {cand.opportunity_score.toFixed(1)}/100{" "}
                      <span className={`font-sans text-[10px] ${prio.cls}`}>({prio.label})</span>
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Market Cap / FDV</dt>
                    <dd className="text-[#CBD5E1]">{mcapDisplay}</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Liquidity</dt>
                    <dd className="font-semibold text-white">{fmtUsd(cand.liquidity_usd, true)}</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">24h Volume</dt>
                    <dd className="text-[#CBD5E1]">
                      {fmtUsd(cand.volume_h24_usd, true)}
                      {cand.signals.volume_acceleration_ratio != null && (
                        <span className="ml-1 text-[10px] text-[#14F195]">
                          ({cand.signals.volume_acceleration_ratio}x)
                        </span>
                      )}
                    </dd>
                  </div>
                </dl>

                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#8E98AD]">
                  <span className="font-data">
                    {cand.freshness_status.toUpperCase()} · {fmtTimestamp(cand.last_updated_at)}
                  </span>
                  <button
                    type="button"
                    onClick={() => setExpandedPool(isExpanded ? null : cand.pool_address)}
                    className="font-medium text-[#14F195] hover:underline"
                  >
                    {isExpanded ? "Hide score breakdown" : "Score breakdown"}
                  </button>
                </div>

                {isExpanded && <DimensionBreakdown cand={cand} />}

                <button
                  type="button"
                  onClick={() => onSelectForInvestigation(cand.report)}
                  className="mt-3 min-h-[40px] w-full rounded-xl border border-[#2E374E] bg-[#121620] px-3 py-2 text-xs font-semibold text-white transition hover:border-[#14F195] hover:text-[#14F195]"
                >
                  Investigate token
                </button>
              </div>
            );
          })}

          {candidates.length === 0 && (
            <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-6 text-center text-xs text-[#8E98AD]">
              {initialLoading || syncing
                ? "Fetching live Solana pools from CoinGecko Analyst API..."
                : "No pools matched this filter or search query in the current live stream."}
            </div>
          )}
        </div>

        {/* Desktop Table (>= md) */}
        <div className="mt-5 hidden overflow-x-auto md:block">
          <table className="w-full min-w-[820px] text-left text-xs">
            <thead>
              <tr className="border-b border-[#202738] text-[11px] font-medium text-[#8E98AD]">
                <th className="py-3 pr-3">Token &amp; Mint</th>
                <th className="py-3 pr-3 text-right">MCap / FDV</th>
                <th className="py-3 pr-3 text-right">Liquidity</th>
                <th className="py-3 pr-3 text-right">24h Volume</th>
                <th className="py-3 pr-3 text-right">Pool Age</th>
                <th className="py-3 pr-3 text-right">Opportunity</th>
                <th className="py-3 pr-3 text-right">Risk Class</th>
                <th className="py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202738]/70">
              {candidates.map((cand) => {
                const isExpanded = expandedPool === cand.pool_address;
                const isNew =
                  newTokenSeenAt[cand.token_address] !== undefined &&
                  nowMs - newTokenSeenAt[cand.token_address] < NEW_BADGE_TTL_MS;
                const prio = fmtPriority(cand.research_priority);
                const mcapDisplay =
                  cand.market_cap_usd != null
                    ? fmtUsd(cand.market_cap_usd, true)
                    : cand.fdv_usd != null
                    ? `${fmtUsd(cand.fdv_usd, true)} FDV`
                    : "Unavailable";

                return (
                  <Fragment key={cand.token_address}>
                    <tr
                      className={`transition hover:bg-[#191F2E]/50 ${
                        isNew ? "bg-[#0F2A21]/25" : ""
                      }`}
                    >
                      <td className="py-3.5 pr-3">
                        <div className="flex items-center gap-2.5">
                          <TokenAvatar src={cand.image_url} symbol={cand.symbol} size={28} />
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <span className="font-semibold text-white">{cand.symbol}</span>
                              {isNew && (
                                <span className="rounded bg-[#0F2A21] px-1.5 py-0.5 font-data text-[9px] font-bold text-[#14F195]">
                                  NEW
                                </span>
                              )}
                              <span className="max-w-[140px] truncate text-[#8E98AD]">{cand.name}</span>
                            </div>
                            <div className="flex items-center gap-1.5 font-data text-[11px] text-[#8E98AD]">
                              <a
                                href={solscanAccountUrl(cand.token_address, "mainnet-beta")}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-0.5 hover:text-[#14F195]"
                              >
                                {shortAddr(cand.token_address)}
                                <ExternalLinkIcon className="h-2.5 w-2.5" />
                              </a>
                              <span>· {cand.dex}</span>
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 pr-3 text-right font-data text-[#CBD5E1]">{mcapDisplay}</td>
                      <td className="py-3.5 pr-3 text-right font-data font-semibold text-white">
                        {fmtUsd(cand.liquidity_usd, true)}
                      </td>
                      <td className="py-3.5 pr-3 text-right font-data text-[#CBD5E1]">
                        <div>{fmtUsd(cand.volume_h24_usd, true)}</div>
                        {cand.signals.volume_acceleration_ratio != null && (
                          <div className="text-[10px] text-[#14F195]">
                            {cand.signals.volume_acceleration_ratio}x 1h pace
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 pr-3 text-right font-data text-[#CBD5E1]">
                        {fmtPoolAge(cand.pool_age_hours)}
                      </td>
                      <td className="py-3.5 pr-3 text-right">
                        <button
                          type="button"
                          onClick={() => setExpandedPool(isExpanded ? null : cand.pool_address)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-1 font-data font-semibold text-white hover:border-[#14F195]"
                        >
                          <span>{cand.opportunity_score.toFixed(1)}</span>
                          <ChevronDownIcon
                            className={`h-3 w-3 text-[#8E98AD] transition-transform ${
                              isExpanded ? "rotate-180" : ""
                            }`}
                          />
                        </button>
                        <div className={`mt-0.5 text-[10px] ${prio.cls}`}>{prio.label}</div>
                      </td>
                      <td className="py-3.5 pr-3 text-right">
                        <span
                          className={`inline-block rounded-lg border px-2 py-0.5 font-data text-[11px] font-semibold ${VERDICT_STYLE[cand.risk_verdict]}`}
                        >
                          {cand.risk_verdict} ({cand.risk_tier})
                        </span>
                        <div className="mt-0.5 font-data text-[10px] text-[#8E98AD]">
                          {cand.freshness_status} · {Math.round(cand.signals.evidence_coverage * 100)}% cov
                        </div>
                      </td>
                      <td className="py-3.5 text-right">
                        <button
                          type="button"
                          onClick={() => onSelectForInvestigation(cand.report)}
                          className="min-h-[36px] rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-1.5 text-xs font-semibold text-white transition hover:border-[#14F195] hover:text-[#14F195]"
                        >
                          Investigate
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="bg-[#0C0F17]/70">
                        <td colSpan={8} className="p-4">
                          <DimensionBreakdown cand={cand} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
              {candidates.length === 0 && (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-sm text-[#8E98AD]">
                    {initialLoading || syncing
                      ? "Fetching live Solana pools and evaluating 6 research dimensions..."
                      : "No pools matched this filter or search query in the current live stream."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Multi-Page Expansion Controls */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#202738] pt-4">
          <div className="font-data text-xs text-[#8E98AD]">
            Showing <strong className="text-white">{candidates.length}</strong> of{" "}
            <strong className="text-white">{allCandidates.length}</strong> tracked pools · Sync cycles:{" "}
            {syncCycleCount}
            {lastSyncedAt ? ` · Last synced ${fmtTimestamp(lastSyncedAt)}` : ""}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {loadedPage < MAX_RADAR_PAGES && allCandidates.length < MAX_ACCUMULATED_POOLS && (
              <button
                type="button"
                onClick={handleLoadMore}
                disabled={loadingMore || syncing}
                className="min-h-[38px] rounded-xl border border-[#14F195]/40 bg-[#0F2A21] px-4 py-1.5 text-xs font-semibold text-[#14F195] transition hover:border-[#14F195] disabled:opacity-50"
              >
                {loadingMore
                  ? `Scanning CoinGecko page ${loadedPage + 1}...`
                  : `Load more pools (+${batchLimit}, page ${loadedPage + 1}/${MAX_RADAR_PAGES})`}
              </button>
            )}
          </div>
        </div>

        {/* Source Attribution & Methodology Footer */}
        {radarMeta && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#202738] bg-[#0C0F17] px-3.5 py-2.5 text-[11px] text-[#8E98AD]">
            <span>{radarMeta.methodology_note}</span>
            <span className="shrink-0 font-data text-[#CBD5E1]">
              {radarMeta.attribution} · Updated {fmtTimestamp(radarMeta.generated_at)}
            </span>
          </div>
        )}
      </section>

      {/* Collapsible Research Tools: CoinGecko Remote MCP & Wallet PnL */}
      <div className="rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-5">
        <button
          type="button"
          onClick={() => setShowTools((v) => !v)}
          className="flex w-full items-center justify-between gap-3 text-left"
        >
          <div>
            <div className="text-sm font-semibold text-white">
              CoinGecko Remote MCP Console &amp; Wallet PnL Forensics
            </div>
            <div className="text-xs text-[#8E98AD]">
              Run live JSON-RPC MCP queries or inspect realized/unrealized PnL for any Solana trader wallet.
            </div>
          </div>
          <ChevronDownIcon
            className={`h-4 w-4 shrink-0 text-[#8E98AD] transition-transform ${
              showTools ? "rotate-180" : ""
            }`}
          />
        </button>

        {showTools && (
          <div className="mt-5 space-y-6 border-t border-[#202738] pt-5">
            <McpConsoleCard />

            <section className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-4 sm:p-5">
              <h2 className="text-sm font-semibold text-white">Solana wallet PnL audit</h2>
              <p className="mt-1 text-xs text-[#8E98AD]">
                Verify realized and unrealized performance via CoinGecko Analyst /onchain/wallets/&#123;addr&#125;/pnl.
              </p>

              <form
                className="mt-3 flex flex-col gap-2 sm:flex-row"
                onSubmit={(e) => {
                  e.preventDefault();
                  lookupWallet();
                }}
              >
                <label htmlFor="radar-wallet-pnl-input" className="sr-only">
                  Solana wallet address
                </label>
                <input
                  id="radar-wallet-pnl-input"
                  value={walletInput}
                  onChange={(e) => setWalletInput(e.target.value)}
                  placeholder="Paste a Solana wallet address"
                  className="min-h-[42px] w-full min-w-0 rounded-xl border border-[#202738] bg-[#121620] px-3 py-2 font-data text-xs text-white placeholder:text-[#8E98AD] focus:border-[#14F195]"
                />
                <button
                  type="submit"
                  disabled={loadingWallet || !walletInput.trim()}
                  className="min-h-[42px] shrink-0 rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] hover:bg-[#2BF5A1] disabled:opacity-50"
                >
                  {loadingWallet ? "Auditing..." : "Audit wallet"}
                </button>
              </form>

              {walletError && (
                <div role="alert" className="mt-3 rounded-xl border border-[#F43F5E]/35 bg-[#2A1219] p-3 text-xs text-[#FDA4AF]">
                  {walletError}
                </div>
              )}

              {walletData && (
                <dl className="mt-4 grid grid-cols-3 gap-3 font-data text-xs">
                  <div className="rounded-xl border border-[#202738] bg-[#121620] p-3">
                    <dt className="text-[#8E98AD]">Realized PnL</dt>
                    <dd className="mt-1 font-semibold text-white">
                      {fmtUsd(walletData.wallet.solana_realized_pnl_usd, true)}
                    </dd>
                  </div>
                  <div className="rounded-xl border border-[#202738] bg-[#121620] p-3">
                    <dt className="text-[#8E98AD]">Unrealized PnL</dt>
                    <dd className="mt-1 font-semibold text-white">
                      {fmtUsd(walletData.wallet.solana_unrealized_pnl_usd, true)}
                    </dd>
                  </div>
                  <div className="rounded-xl border border-[#202738] bg-[#121620] p-3">
                    <dt className="text-[#8E98AD]">Tokens Traded</dt>
                    <dd className="mt-1 font-semibold text-white">
                      {walletData.wallet.solana_tokens.toLocaleString()}
                    </dd>
                  </div>
                </dl>
              )}
            </section>
          </div>
        )}
      </div>
    </div>
  );
}

function DimensionBreakdown({ cand }: { cand: RadarCandidate }) {
  return (
    <div className="mt-3 space-y-3 rounded-2xl border border-[#202738] bg-[#08090D] p-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#8E98AD]">
        <span>
          Source: <strong className="text-[#CBD5E1]">{cand.source}</strong> ({cand.source_endpoint})
        </span>
        <span className="font-data">
          Last updated: {fmtTimestamp(cand.last_updated_at)} · Freshness: {cand.freshness_status}
        </span>
      </div>

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {cand.dimensions.map((dim) => (
          <div
            key={dim.dimension}
            className="rounded-xl border border-[#202738] bg-[#121620] p-2.5"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-white">
                {dim.label} ({dim.weight_pct}%)
              </span>
              <span
                className={`font-data text-[11px] font-semibold ${
                  !dim.data_available
                    ? "text-[#FCD34D]"
                    : dim.raw_score >= 70
                    ? "text-[#14F195]"
                    : dim.raw_score >= 40
                    ? "text-[#CBD5E1]"
                    : "text-[#FDA4AF]"
                }`}
              >
                {dim.data_available ? `${dim.raw_score}/100` : "Unavailable (0)"}
              </span>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-[#8E98AD]">{dim.rationale}</p>
          </div>
        ))}
      </div>

      {cand.data_missing_sources.length > 0 && (
        <div className="rounded-xl border border-[#F59E0B]/35 bg-[#271E0F]/60 px-3 py-2 text-[11px] text-[#FCD34D]">
          Unavailable feeds (never scored positive): {cand.data_missing_sources.join(", ")}
        </div>
      )}
    </div>
  );
}
