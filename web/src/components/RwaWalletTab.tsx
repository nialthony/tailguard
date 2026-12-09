"use client";

import { useEffect, useState } from "react";
import { RefreshIcon } from "@/components/Icons";
import { McpConsoleCard } from "@/components/McpConsoleCard";
import { TokenAvatar } from "@/components/TokenAvatar";
import {
  fmtUsd,
  RawDataReceipt,
  RWABenchmarkRow,
  ScoutReport,
  shortAddr,
  tailguardApi,
  Verdict,
  WalletPnLResponse,
} from "@/lib/api";

const SAMPLE_SOLANA_WALLET = "AgmLJBMDCqWynYnQiPCuj9ewsNNsBJXyzoUhD9LJzN51";

const VERDICT_STYLE: Record<Verdict, string> = {
  ALLOW: "border-[#14F195]/30 bg-[#0F2A21] text-[#14F195]",
  CAUTION: "border-[#F59E0B]/35 bg-[#271E0F] text-[#FCD34D]",
  BLOCK: "border-[#F43F5E]/35 bg-[#2A1219] text-[#FDA4AF]",
  UNKNOWN: "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]",
};

interface ExploreTabProps {
  feed: ScoutReport[];
  loadingFeed: boolean;
  onRefreshFeed: () => void;
  onSelectForSwap: (report: ScoutReport) => void;
}

export function RwaWalletTab({
  feed,
  loadingFeed,
  onRefreshFeed,
  onSelectForSwap,
}: ExploreTabProps) {
  const [rwas, setRwas] = useState<RWABenchmarkRow[]>([]);
  const [rwaReceipt, setRwaReceipt] = useState<RawDataReceipt | null>(null);
  const [loadingRwa, setLoadingRwa] = useState(false);
  const [rwaError, setRwaError] = useState<string | null>(null);

  const [walletInput, setWalletInput] = useState(SAMPLE_SOLANA_WALLET);
  const [walletData, setWalletData] = useState<WalletPnLResponse | null>(null);
  const [loadingWallet, setLoadingWallet] = useState(false);
  const [walletError, setWalletError] = useState<string | null>(null);

  const loadRwas = async () => {
    setLoadingRwa(true);
    setRwaError(null);
    try {
      const res = await tailguardApi.rwaBenchmarks();
      setRwas(res.benchmarks);
      setRwaReceipt(res.receipt);
    } catch (err) {
      setRwaError(err instanceof Error ? err.message : "Could not load CoinGecko RWA markets.");
    } finally {
      setLoadingRwa(false);
    }
  };

  useEffect(() => {
    loadRwas();
  }, []);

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

  return (
    <div className="mx-auto w-full max-w-6xl min-w-0 space-y-6 sm:space-y-8">
      {/* Section 1: Solana Long-Tail Discovery (Mobile cards + Desktop table) */}
      <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold tracking-tight text-white sm:text-xl">
              Solana long-tail pools
            </h1>
            <p className="mt-1 text-xs text-[#8E98AD] sm:text-sm">
              Live CoinGecko trending and newly created DEX pools audited for holder concentration, authorities, and sell-only top-trader flow.
            </p>
          </div>
          <button
            type="button"
            onClick={onRefreshFeed}
            disabled={loadingFeed}
            className="inline-flex min-h-[44px] shrink-0 items-center gap-2 rounded-xl border border-[#202738] bg-[#0C0F17] px-4 py-2 text-xs font-semibold text-white transition hover:border-[#2E374E] hover:bg-[#191F2E] disabled:opacity-50"
          >
            <RefreshIcon className={`h-3.5 w-3.5 ${loadingFeed ? "animate-spin" : ""}`} />
            {loadingFeed ? "Scanning..." : "Rescan pools"}
          </button>
        </div>

        {/* Mobile Stacked Cards (< md): zero horizontal clipping */}
        <div className="mt-4 space-y-3 md:hidden">
          {feed.map((item) => {
            const d = item.dossier;
            return (
              <div
                key={d.pool_address}
                className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <TokenAvatar src={d.image_url} symbol={d.symbol} size={30} />
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-white">{d.symbol}</div>
                      <div className="truncate font-data text-[11px] text-[#8E98AD]">
                        {d.pair_name} · {d.dex}
                      </div>
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-lg border px-2 py-0.5 font-data text-[11px] font-semibold ${VERDICT_STYLE[d.verdict]}`}
                  >
                    {d.verdict} {d.safety_score}
                  </span>
                </div>

                <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-[#202738] pt-2.5 font-data text-xs">
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Price</dt>
                    <dd className="text-[#CBD5E1]">{fmtUsd(d.metrics.price_usd)}</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Liquidity</dt>
                    <dd className="font-semibold text-white">
                      {fmtUsd(d.metrics.liquidity_usd, true)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Non-LP Top 10</dt>
                    <dd className="text-[#CBD5E1]">{d.metrics.non_lp_top_10_pct.toFixed(1)}%</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Sell-only flow</dt>
                    <dd
                      className={
                        d.metrics.zero_cost_dump_total_usd > 0
                          ? "text-[#FDA4AF]"
                          : "text-[#14F195]"
                      }
                    >
                      {d.metrics.zero_cost_dump_total_usd > 0
                        ? `${fmtUsd(d.metrics.zero_cost_dump_total_usd, true)} (${d.metrics.zero_cost_dumper_count})`
                        : "$0"}
                    </dd>
                  </div>
                </dl>

                <button
                  type="button"
                  onClick={() => onSelectForSwap(item)}
                  className="mt-3 min-h-[40px] w-full rounded-xl border border-[#2E374E] bg-[#121620] px-3 py-2 text-xs font-semibold text-white transition hover:border-[#14F195] hover:text-[#14F195]"
                >
                  Open in Swap
                </button>
              </div>
            );
          })}
          {feed.length === 0 && (
            <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-6 text-center text-xs text-[#8E98AD]">
              {loadingFeed
                ? "Fetching live Solana pools and running CoinGecko forensics..."
                : "No pools loaded yet. Tap Rescan pools to query CoinGecko."}
            </div>
          )}
        </div>

        {/* Desktop Table (>= md) */}
        <div className="mt-5 hidden overflow-x-auto md:block">
          <table className="w-full min-w-[680px] text-left text-sm">
            <thead>
              <tr className="border-b border-[#202738] text-xs font-medium text-[#8E98AD]">
                <th className="py-3 pr-4">Pool</th>
                <th className="py-3 pr-4 text-right">Price</th>
                <th className="py-3 pr-4 text-right">Liquidity</th>
                <th className="py-3 pr-4 text-right">Non-LP Top 10</th>
                <th className="py-3 pr-4 text-right">Sell-only flow</th>
                <th className="py-3 pr-4 text-right">Verdict</th>
                <th className="py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#202738]/70">
              {feed.map((item) => {
                const d = item.dossier;
                return (
                  <tr key={d.pool_address} className="transition hover:bg-[#191F2E]/60">
                    <td className="py-3.5 pr-4">
                      <div className="flex items-center gap-2.5">
                        <TokenAvatar src={d.image_url} symbol={d.symbol} size={28} />
                        <div>
                          <div className="font-semibold text-white">{d.symbol}</div>
                          <div className="font-data text-xs text-[#8E98AD]">
                            {d.pair_name} · {d.dex}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 text-right font-data text-xs text-[#CBD5E1]">
                      {fmtUsd(d.metrics.price_usd)}
                    </td>
                    <td className="py-3.5 pr-4 text-right font-data text-xs text-white">
                      {fmtUsd(d.metrics.liquidity_usd, true)}
                    </td>
                    <td className="py-3.5 pr-4 text-right font-data text-xs text-[#CBD5E1]">
                      {d.metrics.non_lp_top_10_pct.toFixed(1)}%
                    </td>
                    <td className="py-3.5 pr-4 text-right font-data text-xs">
                      {d.metrics.zero_cost_dump_total_usd > 0 ? (
                        <span className="text-[#FDA4AF]">
                          {fmtUsd(d.metrics.zero_cost_dump_total_usd, true)} ({d.metrics.zero_cost_dumper_count})
                        </span>
                      ) : (
                        <span className="text-[#14F195]">$0</span>
                      )}
                    </td>
                    <td className="py-3.5 pr-4 text-right">
                      <span
                        className={`inline-block rounded-lg border px-2.5 py-1 font-data text-xs font-semibold ${VERDICT_STYLE[d.verdict]}`}
                      >
                        {d.verdict} {d.safety_score}
                      </span>
                    </td>
                    <td className="py-3.5 text-right">
                      <button
                        type="button"
                        onClick={() => onSelectForSwap(item)}
                        className="min-h-[36px] rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-1.5 text-xs font-semibold text-white transition hover:border-[#14F195] hover:text-[#14F195]"
                      >
                        Open in Swap
                      </button>
                    </td>
                  </tr>
                );
              })}
              {feed.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-sm text-[#8E98AD]">
                    {loadingFeed
                      ? "Fetching live Solana pools and running CoinGecko forensics..."
                      : "No pools loaded yet. Click Rescan pools to query CoinGecko."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Section 2: Tokenized RWA Safe-Havens + Wallet PnL (min-w-0 prevents grid clipping!) */}
      <div className="grid min-w-0 gap-6 lg:grid-cols-12">
        <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-white">
                Tokenized RWA safe-haven benchmarks
              </h2>
              <p className="mt-1 text-xs text-[#8E98AD]">
                Live CoinGecko /rwas/markets ranked by 24h stability for Jupiter defensive auto-hedging.
              </p>
            </div>
            <button
              type="button"
              onClick={loadRwas}
              disabled={loadingRwa}
              className="inline-flex min-h-[40px] shrink-0 items-center gap-1.5 rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-1.5 text-xs font-medium text-[#CBD5E1] hover:border-[#2E374E] hover:text-white"
            >
              <RefreshIcon className={`h-3.5 w-3.5 ${loadingRwa ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>

          {rwaError && (
            <div className="mt-4 rounded-xl border border-[#F43F5E]/35 bg-[#2A1219] p-3 text-xs text-[#FDA4AF]">
              {rwaError}
            </div>
          )}

          {/* Mobile RWA Cards (< sm): zero horizontal clipping */}
          <div className="mt-4 space-y-2.5 sm:hidden">
            {rwas.map((row) => (
              <div
                key={row.id}
                className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <TokenAvatar src={row.image_url} symbol={row.symbol} size={26} />
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-white">{row.name}</div>
                      <div className="truncate font-data text-[11px] text-[#8E98AD]">
                        {row.symbol} · {row.asset_type}
                        {row.solana_mint ? " · Solana route" : ""}
                      </div>
                    </div>
                  </div>
                  <span className="shrink-0 rounded-lg border border-[#14F195]/30 bg-[#0F2A21] px-2 py-0.5 font-data text-xs font-semibold text-[#14F195]">
                    {row.stability_score}/100
                  </span>
                </div>

                <dl className="mt-2.5 grid grid-cols-3 gap-2 border-t border-[#202738] pt-2.5 font-data text-xs">
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Price</dt>
                    <dd className="text-white">{fmtUsd(row.current_price_usd)}</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">24h</dt>
                    <dd
                      className={
                        row.price_change_24h_pct >= 0 ? "text-[#14F195]" : "text-[#FDA4AF]"
                      }
                    >
                      {row.price_change_24h_pct >= 0 ? "+" : ""}
                      {row.price_change_24h_pct.toFixed(2)}%
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#8E98AD]">Volume</dt>
                    <dd className="text-[#CBD5E1]">{fmtUsd(row.volume_24h_usd, true)}</dd>
                  </div>
                </dl>
              </div>
            ))}
            {rwas.length === 0 && !rwaError && (
              <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-5 text-center text-xs text-[#8E98AD]">
                {loadingRwa ? "Loading CoinGecko RWA markets..." : "No RWA records returned."}
              </div>
            )}
          </div>

          {/* Tablet/Desktop RWA Table (>= sm, scrollable container with min-w-0 parent) */}
          <div className="mt-4 hidden overflow-x-auto sm:block">
            <table className="w-full min-w-[520px] text-left text-xs">
              <thead>
                <tr className="border-b border-[#202738] text-[#8E98AD]">
                  <th className="py-2.5 pr-3">Asset</th>
                  <th className="py-2.5 pr-3">Type</th>
                  <th className="py-2.5 pr-3 text-right">Price</th>
                  <th className="py-2.5 pr-3 text-right">24h</th>
                  <th className="py-2.5 pr-3 text-right">Volume</th>
                  <th className="py-2.5 text-right">Stability</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#202738]/70">
                {rwas.map((row) => (
                  <tr key={row.id} className="hover:bg-[#191F2E]/50">
                    <td className="py-3 pr-3">
                      <div className="flex items-center gap-2.5">
                        <TokenAvatar src={row.image_url} symbol={row.symbol} size={24} />
                        <div>
                          <div className="font-semibold text-white">{row.name}</div>
                          <div className="font-data text-[11px] text-[#8E98AD]">
                            {row.symbol}
                            {row.solana_mint ? " · Solana route ready" : ""}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 pr-3 capitalize text-[#CBD5E1]">{row.asset_type}</td>
                    <td className="py-3 pr-3 text-right font-data text-white">
                      {fmtUsd(row.current_price_usd)}
                    </td>
                    <td
                      className={`py-3 pr-3 text-right font-data ${
                        row.price_change_24h_pct >= 0 ? "text-[#14F195]" : "text-[#FDA4AF]"
                      }`}
                    >
                      {row.price_change_24h_pct >= 0 ? "+" : ""}
                      {row.price_change_24h_pct.toFixed(2)}%
                    </td>
                    <td className="py-3 pr-3 text-right font-data text-[#CBD5E1]">
                      {fmtUsd(row.volume_24h_usd, true)}
                    </td>
                    <td className="py-3 text-right font-data font-semibold text-[#14F195]">
                      {row.stability_score}/100
                    </td>
                  </tr>
                ))}
                {rwas.length === 0 && !rwaError && (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-[#8E98AD]">
                      {loadingRwa ? "Loading CoinGecko RWA markets..." : "No RWA records returned."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {rwaReceipt && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#0C0F17] px-3 py-2 font-data text-[11px] text-[#8E98AD]">
              <span className="truncate">Source: {rwaReceipt.endpoint}</span>
              <span>
                sha256:{rwaReceipt.sha256_prefix} · {rwaReceipt.latency_ms}ms
              </span>
            </div>
          )}
        </section>

        <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6 lg:col-span-5">
          <h2 className="text-base font-semibold text-white">Solana wallet PnL audit</h2>
          <p className="mt-1 text-xs text-[#8E98AD]">
            Verify realized and unrealized long-tail performance via CoinGecko Analyst /onchain/wallets/&#123;addr&#125;/pnl.
          </p>

          <form
            className="mt-4 space-y-2.5"
            onSubmit={(e) => {
              e.preventDefault();
              lookupWallet();
            }}
          >
            <label htmlFor="wallet-pnl-input" className="block text-xs font-medium text-[#CBD5E1]">
              Solana wallet address
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                id="wallet-pnl-input"
                value={walletInput}
                onChange={(e) => setWalletInput(e.target.value)}
                placeholder="Paste a Solana wallet address"
                className="min-h-[44px] w-full min-w-0 rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white placeholder:text-[#8E98AD] focus:border-[#14F195]"
              />
              <button
                type="submit"
                disabled={loadingWallet || !walletInput.trim()}
                className="min-h-[44px] shrink-0 rounded-xl bg-[#14F195] px-4 py-2 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
              >
                {loadingWallet ? "Auditing..." : "Audit"}
              </button>
            </div>
          </form>

          <button
            type="button"
            onClick={() => {
              setWalletInput(SAMPLE_SOLANA_WALLET);
              lookupWallet(SAMPLE_SOLANA_WALLET);
            }}
            className="mt-2.5 text-left text-xs font-medium text-[#14F195] hover:underline"
          >
            Load live top-trader whale ({shortAddr(SAMPLE_SOLANA_WALLET)})
          </button>

          {walletError && (
            <div
              role="alert"
              className="mt-4 rounded-xl border border-[#F43F5E]/35 bg-[#2A1219] p-3 text-xs text-[#FDA4AF]"
            >
              {walletError}
            </div>
          )}

          {walletData ? (
            <div className="mt-5 space-y-3">
              <div className="break-all rounded-xl bg-[#0C0F17] p-3 font-data text-xs text-[#CBD5E1]">
                {walletData.wallet.wallet_address}
              </div>
              <dl className="grid grid-cols-2 gap-3">
                <div className="min-w-0 rounded-xl border border-[#202738] bg-[#0C0F17] p-3.5">
                  <dt className="text-xs text-[#8E98AD]">Realized PnL</dt>
                  <dd
                    className={`mt-1 truncate font-data text-base font-semibold sm:text-lg ${
                      walletData.wallet.solana_realized_pnl_usd >= 0
                        ? "text-[#14F195]"
                        : "text-[#FDA4AF]"
                    }`}
                  >
                    {fmtUsd(walletData.wallet.solana_realized_pnl_usd, true)}
                  </dd>
                </div>
                <div className="min-w-0 rounded-xl border border-[#202738] bg-[#0C0F17] p-3.5">
                  <dt className="text-xs text-[#8E98AD]">Unrealized PnL</dt>
                  <dd
                    className={`mt-1 truncate font-data text-base font-semibold sm:text-lg ${
                      walletData.wallet.solana_unrealized_pnl_usd >= 0
                        ? "text-[#14F195]"
                        : "text-[#FDA4AF]"
                    }`}
                  >
                    {fmtUsd(walletData.wallet.solana_unrealized_pnl_usd, true)}
                  </dd>
                </div>
              </dl>
              <div className="flex items-center justify-between rounded-xl border border-[#202738] bg-[#0C0F17] px-3.5 py-2.5 text-xs">
                <span className="text-[#8E98AD]">Solana tokens traded</span>
                <span className="font-data font-semibold text-white">
                  {walletData.wallet.solana_tokens.toLocaleString()}
                </span>
              </div>
              <div className="break-all font-data text-[11px] text-[#8E98AD]">
                Receipt sha256:{walletData.receipt.sha256_prefix} · {walletData.receipt.latency_ms}ms
              </div>
            </div>
          ) : (
            <div className="mt-5 rounded-xl border border-[#202738] bg-[#0C0F17] p-5 text-xs text-[#8E98AD]">
              Submit a Solana wallet address above to pull verified onchain PnL from CoinGecko Analyst API.
            </div>
          )}
        </section>
      </div>

      {/* Section 3: Live CoinGecko Remote MCP Execution Console */}
      <McpConsoleCard />
    </div>
  );
}
