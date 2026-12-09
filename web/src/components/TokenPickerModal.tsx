"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { CloseIcon, SearchGlassIcon } from "@/components/Icons";
import { TokenAvatar } from "@/components/TokenAvatar";
import { fmtUsd, ScoutReport, shortAddr, Verdict } from "@/lib/api";

interface TokenPickerModalProps {
  open: boolean;
  onClose: () => void;
  feed: ScoutReport[];
  loadingFeed: boolean;
  canonicalLogos: Record<string, string>;
  onSelectReport: (report: ScoutReport) => void;
  onInspectAddress: (mintAddress: string) => void;
}

const VERDICT_PILL: Record<Verdict, string> = {
  ALLOW: "bg-[#0F2A21] text-[#14F195] border-[#14F195]/30",
  CAUTION: "bg-[#271E0F] text-[#FCD34D] border-[#F59E0B]/35",
  BLOCK: "bg-[#2A1219] text-[#FDA4AF] border-[#F43F5E]/35",
  UNKNOWN: "bg-[#271E0F] text-[#FCD34D] border-[#F59E0B]/40",
};

const QUICK_MINTS = [
  { symbol: "SOL", name: "Solana (baseline)", mint: "So11111111111111111111111111111111111111112" },
  { symbol: "JUP", name: "Jupiter", mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN" },
  { symbol: "BONK", name: "Bonk", mint: "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263" },
  { symbol: "BRK.Bx", name: "Berkshire xStock", mint: "Xs6B6zawENwAbWVi7w92rjazLuAr5Az59qgWKcNb45x" },
];

export function TokenPickerModal({
  open,
  onClose,
  feed,
  loadingFeed,
  canonicalLogos,
  onSelectReport,
  onInspectAddress,
}: TokenPickerModalProps) {
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!prefersReduced && dialogRef.current) {
      const ctx = gsap.context(() => {
        gsap.fromTo(
          dialogRef.current,
          { opacity: 0, y: 10, scale: 0.97 },
          { opacity: 1, y: 0, scale: 1, duration: 0.22, ease: "power3.out" }
        );
      });
      return () => {
        ctx.revert();
        window.removeEventListener("keydown", onKeyDown);
      };
    }

    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const trimmed = query.trim();
  const isLikelyMint = trimmed.length >= 32 && trimmed.length <= 50 && !trimmed.includes(" ");
  const filtered = feed.filter((item) => {
    if (!trimmed) return true;
    const q = trimmed.toLowerCase();
    return (
      item.dossier.symbol.toLowerCase().includes(q) ||
      item.dossier.name.toLowerCase().includes(q) ||
      item.dossier.token_address.toLowerCase().includes(q)
    );
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="token-picker-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="w-full max-w-md rounded-3xl border border-[#202738] bg-[#121620] p-5 shadow-[0_24px_64px_-16px_rgba(0,0,0,0.85)]"
      >
        <div className="flex items-center justify-between">
          <h2 id="token-picker-title" className="text-base font-semibold text-white">
            Select a Solana token
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close token selector"
            className="flex h-9 w-9 items-center justify-center rounded-xl text-[#8E98AD] transition hover:bg-[#191F2E] hover:text-white"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4">
          <label htmlFor="token-search-input" className="sr-only">
            Search by symbol or paste Solana token mint address
          </label>
          <div className="relative">
            <SearchGlassIcon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8E98AD]" />
            <input
              ref={inputRef}
              id="token-search-input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search symbol or paste Solana mint address"
              className="min-h-[44px] w-full rounded-2xl border border-[#202738] bg-[#0C0F17] py-2.5 pl-10 pr-4 text-sm text-white placeholder:text-[#8E98AD] focus:border-[#14F195]"
            />
          </div>
        </div>

        {/* Quick well-known Solana tokens with CoinGecko logos */}
        <div className="mt-3 flex flex-wrap gap-2">
          {QUICK_MINTS.map((t) => (
            <button
              key={t.mint}
              type="button"
              onClick={() => {
                onInspectAddress(t.mint);
                onClose();
              }}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-1.5 text-xs font-medium text-[#CBD5E1] transition hover:border-[#2E374E] hover:bg-[#191F2E] hover:text-white"
            >
              <TokenAvatar src={canonicalLogos[t.symbol]} symbol={t.symbol} size={18} />
              <span>{t.symbol}</span>
            </button>
          ))}
        </div>

        {isLikelyMint && (
          <button
            type="button"
            onClick={() => {
              onInspectAddress(trimmed);
              onClose();
            }}
            className="mt-3 min-h-[44px] w-full rounded-xl bg-[#14F195] px-4 py-2.5 text-sm font-semibold text-[#08090D] transition hover:bg-[#2BF5A1]"
          >
            Audit pasted mint ({shortAddr(trimmed)})
          </button>
        )}

        <div className="mt-4 border-t border-[#202738] pt-3">
          <div className="mb-2 flex items-center justify-between text-xs text-[#8E98AD]">
            <span>Live Solana long-tail pools (CoinGecko)</span>
            <span className="font-data">{filtered.length} pools</span>
          </div>

          <div className="max-h-72 space-y-1 overflow-y-auto pr-1">
            {loadingFeed && feed.length === 0 && (
              <div className="rounded-xl bg-[#0C0F17] p-4 text-center text-xs text-[#8E98AD]">
                Loading live Solana pools from CoinGecko Analyst API...
              </div>
            )}

            {!loadingFeed && filtered.length === 0 && (
              <div className="rounded-xl bg-[#0C0F17] p-4 text-center text-xs text-[#8E98AD]">
                No matching pools in the current scan. Paste any Solana mint address above to audit it directly.
              </div>
            )}

            {filtered.map((item) => {
              const d = item.dossier;
              return (
                <button
                  key={d.pool_address}
                  type="button"
                  onClick={() => {
                    onSelectReport(item);
                    onClose();
                  }}
                  className="flex min-h-[56px] w-full items-center justify-between rounded-xl px-3 py-2 text-left transition hover:bg-[#191F2E]"
                >
                  <div className="flex min-w-0 items-center gap-2.5 pr-3">
                    <TokenAvatar src={d.image_url} symbol={d.symbol} size={28} />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-semibold text-white">{d.symbol}</span>
                        <span className="text-xs text-[#8E98AD]">{d.dex}</span>
                      </div>
                      <div className="font-data truncate text-xs text-[#8E98AD]">
                        {shortAddr(d.token_address)} · Liq {fmtUsd(d.metrics.liquidity_usd, true)}
                      </div>
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    <span
                      className={`inline-block rounded-lg border px-2 py-0.5 font-data text-[11px] font-semibold ${VERDICT_PILL[d.verdict]}`}
                    >
                      {d.verdict} {d.safety_score}
                    </span>
                    {d.metrics.zero_cost_dump_total_usd > 0 && (
                      <div className="mt-0.5 font-data text-[11px] text-[#FDA4AF]">
                        Sell-only {fmtUsd(d.metrics.zero_cost_dump_total_usd, true)}
                      </div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

