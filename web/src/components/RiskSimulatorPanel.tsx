"use client";

import { useEffect, useState } from "react";
import {
  fmtTimestamp,
  fmtUsd,
  MaxAcceptableRisk,
  shortAddr,
  SimulationOutcome,
  tailguardApi,
  TradeSimulationResult,
} from "@/lib/api";

const OUTCOME_STYLE: Record<SimulationOutcome, { chip: string; border: string; label: string }> = {
  ALLOW: {
    chip: "border-[#14F195]/35 bg-[#0F2A21] text-[#14F195]",
    border: "border-[#14F195]/30",
    label: "ALLOW (Preparation Eligible)",
  },
  WARN: {
    chip: "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]",
    border: "border-[#F59E0B]/35",
    label: "WARN (Review Required)",
  },
  BLOCK: {
    chip: "border-[#F43F5E]/40 bg-[#2A1219] text-[#FDA4AF]",
    border: "border-[#F43F5E]/40",
    label: "BLOCK (Preparation Rejected)",
  },
  UNKNOWN: {
    chip: "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]",
    border: "border-[#F59E0B]/40",
    label: "UNKNOWN (Fail-Closed)",
  },
};

const QUICK_PRESETS = [
  { label: "SOL (baseline)", mint: "So11111111111111111111111111111111111111112" },
  { label: "JUP", mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN" },
  { label: "BONK", mint: "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263" },
];

interface RiskSimulatorPanelProps {
  defaultMint?: string;
  connectedWallet?: string;
}

export function RiskSimulatorPanel({
  defaultMint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
  connectedWallet = "",
}: RiskSimulatorPanelProps) {
  const [mint, setMint] = useState(defaultMint);
  const [amountUsd, setAmountUsd] = useState("100");
  const [slippagePct, setSlippagePct] = useState("1.0");
  const [maxRisk, setMaxRisk] = useState<MaxAcceptableRisk>("MEDIUM");
  const [minLiqInput, setMinLiqInput] = useState("50000");
  const [includeQuote, setIncludeQuote] = useState(true);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TradeSimulationResult | null>(null);

  useEffect(() => {
    if (defaultMint) setMint(defaultMint);
  }, [defaultMint]);

  const parsedAmt = Number(amountUsd);
  const parsedSlipBps = Math.round(Number(slippagePct) * 100);
  const parsedMinLiq = minLiqInput.trim() === "" ? undefined : Number(minLiqInput);

  const inputError =
    !mint.trim()
      ? "Enter a Solana token mint address."
      : !Number.isFinite(parsedAmt) || parsedAmt <= 0
      ? "Enter a positive trade size in USD."
      : !Number.isFinite(parsedSlipBps) || parsedSlipBps < 1 || parsedSlipBps > 500
      ? "Max slippage must be between 0.01% and 5.0% (500 bps)."
      : parsedMinLiq !== undefined && (!Number.isFinite(parsedMinLiq) || parsedMinLiq < 5000)
      ? "Optional min liquidity policy cannot be lower than $5,000."
      : null;

  const runSimulation = async () => {
    if (inputError || busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await tailguardApi.simulateTrade({
        token_address: mint.trim(),
        amount_usd: parsedAmt,
        quote_currency: "USDC",
        max_slippage_bps: parsedSlipBps,
        max_acceptable_risk: maxRisk,
        min_liquidity_usd: parsedMinLiq,
        wallet_address: connectedWallet || undefined,
        include_jupiter_quote: includeQuote,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Trade risk simulation failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto w-full max-w-6xl min-w-0 space-y-6">
      <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="inline-flex flex-wrap items-center gap-2">
              <span className="rounded-lg border border-[#14F195]/30 bg-[#0F2A21] px-2.5 py-0.5 font-data text-[11px] font-semibold text-[#14F195]">
                SIMULATION ONLY (NO SWAP EXECUTED)
              </span>
              <span className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-0.5 font-data text-[11px] text-[#CBD5E1]">
                Fail-closed on stale or missing data
              </span>
            </div>
            <h1 className="mt-2.5 text-lg font-semibold tracking-tight text-white sm:text-xl">
              What-If Trade Risk Simulator
            </h1>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed text-[#8E98AD] sm:text-sm">
              Test position size vs pool liquidity, real Jupiter route price impact, slippage bounds, Solana RPC/CoinGecko security findings, and PolicyGate compliance before preparing any transaction.
            </p>
          </div>
        </div>

        <form
          className="mt-5 grid gap-4 md:grid-cols-12"
          onSubmit={(e) => {
            e.preventDefault();
            runSimulation();
          }}
        >
          <div className="md:col-span-6">
            <label htmlFor="sim-mint" className="block text-xs font-medium text-[#CBD5E1]">
              Solana token mint
            </label>
            <input
              id="sim-mint"
              value={mint}
              onChange={(e) => setMint(e.target.value)}
              placeholder="Paste Solana token mint address"
              className="mt-1.5 min-h-[42px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
            />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {QUICK_PRESETS.map((p) => (
                <button
                  key={p.mint}
                  type="button"
                  onClick={() => setMint(p.mint)}
                  className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-1 font-data text-[11px] text-[#CBD5E1] hover:border-[#14F195] hover:text-[#14F195]"
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <div className="md:col-span-3">
            <label htmlFor="sim-amount" className="block text-xs font-medium text-[#CBD5E1]">
              Intended trade size (USDC)
            </label>
            <input
              id="sim-amount"
              type="number"
              min="1"
              step="any"
              value={amountUsd}
              onChange={(e) => setAmountUsd(e.target.value)}
              className="mt-1.5 min-h-[42px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
            />
            <div className="mt-2 flex flex-wrap gap-1">
              {[25, 100, 500, 2500].map((v) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setAmountUsd(String(v))}
                  className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2 py-0.5 font-data text-[10px] text-[#8E98AD] hover:text-white"
                >
                  ${v}
                </button>
              ))}
            </div>
          </div>

          <div className="md:col-span-3">
            <label htmlFor="sim-slippage" className="block text-xs font-medium text-[#CBD5E1]">
              Max slippage % (limit 5.0%)
            </label>
            <input
              id="sim-slippage"
              type="number"
              min="0.1"
              max="5.0"
              step="0.1"
              value={slippagePct}
              onChange={(e) => setSlippagePct(e.target.value)}
              className="mt-1.5 min-h-[42px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
            />
            <div className="mt-2 flex flex-wrap gap-1">
              {["0.5", "1.0", "2.0", "5.0"].map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setSlippagePct(s)}
                  className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2 py-0.5 font-data text-[10px] text-[#8E98AD] hover:text-white"
                >
                  {s}%
                </button>
              ))}
            </div>
          </div>

          <div className="md:col-span-4">
            <label htmlFor="sim-max-risk" className="block text-xs font-medium text-[#CBD5E1]">
              Max acceptable risk tier
            </label>
            <select
              id="sim-max-risk"
              value={maxRisk}
              onChange={(e) => setMaxRisk(e.target.value as MaxAcceptableRisk)}
              className="mt-1.5 min-h-[42px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
            >
              <option value="LOW">LOW (strictest)</option>
              <option value="MEDIUM">MEDIUM (balanced)</option>
              <option value="HIGH">HIGH (warnings allowed)</option>
            </select>
          </div>

          <div className="md:col-span-4">
            <label htmlFor="sim-min-liq" className="block text-xs font-medium text-[#CBD5E1]">
              Min liquidity policy (USD, floor $5,000)
            </label>
            <input
              id="sim-min-liq"
              type="number"
              min="5000"
              step="1000"
              value={minLiqInput}
              onChange={(e) => setMinLiqInput(e.target.value)}
              className="mt-1.5 min-h-[42px] w-full rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 font-data text-xs text-white focus:border-[#14F195]"
            />
          </div>

          <div className="flex flex-col justify-end gap-2 md:col-span-4">
            <label className="inline-flex items-center gap-2 text-xs text-[#CBD5E1]">
              <input
                type="checkbox"
                checked={includeQuote}
                onChange={(e) => setIncludeQuote(e.target.checked)}
                className="h-4 w-4 accent-[#14F195]"
              />
              <span>Fetch live Jupiter route quote preview (read-only)</span>
            </label>
            <button
              type="submit"
              disabled={busy || Boolean(inputError)}
              className="min-h-[44px] w-full rounded-xl bg-[#14F195] px-4 py-2.5 text-xs font-bold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:cursor-not-allowed disabled:opacity-45"
            >
              {busy ? "Simulating position risk..." : "Run What-If Risk Simulation"}
            </button>
          </div>
        </form>

        {inputError && (
          <div role="alert" className="mt-3 text-xs text-[#FDA4AF]">
            {inputError}
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="mt-4 rounded-2xl border border-[#F43F5E]/40 bg-[#2A1219] p-3.5 text-xs text-[#FDA4AF]"
          >
            {error}
          </div>
        )}
      </section>

      {result && (
        <section
          className={`min-w-0 space-y-4 rounded-3xl border bg-[#121620] p-4 sm:p-6 ${OUTCOME_STYLE[result.outcome].border}`}
        >
          {/* Outcome Header */}
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-lg border px-2.5 py-1 font-data text-xs font-bold ${OUTCOME_STYLE[result.outcome].chip}`}
                >
                  {OUTCOME_STYLE[result.outcome].label}
                </span>
                <span className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-1 font-data text-[11px] text-[#CBD5E1]">
                  Swap Executed: NO (Simulation Only)
                </span>
              </div>
              <h2 className="mt-2.5 text-base font-semibold text-white">
                {result.name} ({result.symbol}) · {fmtUsd(result.intended_amount_usd)} {result.quote_currency}
              </h2>
              <div className="mt-1 font-data text-[11px] text-[#8E98AD]">
                Mint: {shortAddr(result.token_address)} · DEX: {result.dex} · Simulated {fmtTimestamp(result.simulated_at)}
              </div>
            </div>
            <div className="text-right font-data text-xs">
              <div className="text-[#8E98AD]">Execution Preparation</div>
              <div
                className={`mt-0.5 font-bold ${
                  result.execution_preparation_allowed ? "text-[#14F195]" : "text-[#FDA4AF]"
                }`}
              >
                {result.execution_preparation_allowed ? "ELIGIBLE" : "BLOCKED (FAIL-CLOSED)"}
              </div>
            </div>
          </div>

          {/* 4 Key Simulation Cards */}
          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5">
              <dt className="text-[11px] text-[#8E98AD]">Position vs Pool Liquidity</dt>
              <dd className="mt-1 font-data text-sm font-semibold text-white">
                {result.position_liquidity.position_to_liquidity_pct != null
                  ? `${result.position_liquidity.position_to_liquidity_pct.toFixed(3)}% of pool`
                  : "Unavailable"}
              </dd>
              <div className="mt-1 font-data text-[11px] text-[#CBD5E1]">
                Adequacy: {result.position_liquidity.adequacy} ({fmtUsd(result.position_liquidity.pool_liquidity_usd, true)})
              </div>
            </div>

            <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5">
              <dt className="text-[11px] text-[#8E98AD]">Jupiter Route Price Impact</dt>
              <dd className="mt-1 font-data text-sm font-semibold text-white">
                {result.quote_preview.status === "available" &&
                result.quote_preview.estimated_price_impact_pct != null
                  ? `${result.quote_preview.estimated_price_impact_pct}%`
                  : "Not quoted"}
              </dd>
              <div className="mt-1 font-data text-[11px] text-[#8E98AD]">
                Status: {result.quote_preview.status}
              </div>
            </div>

            <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5">
              <dt className="text-[11px] text-[#8E98AD]">Slippage &amp; Holders</dt>
              <dd className="mt-1 font-data text-sm font-semibold text-white">
                {result.slippage_status}
              </dd>
              <div className="mt-1 font-data text-[11px] text-[#CBD5E1]">
                Non-LP Top10:{" "}
                {result.holder_concentration_pct != null
                  ? `${result.holder_concentration_pct}% (${result.holder_concentration_status})`
                  : "Unavailable"}
              </div>
            </div>

            <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5">
              <dt className="text-[11px] text-[#8E98AD]">Coverage &amp; Freshness</dt>
              <dd className="mt-1 font-data text-sm font-semibold text-white">
                {Math.round(result.data_coverage * 100)}% · {result.data_freshness}
              </dd>
              <div className="mt-1 font-data text-[11px] text-[#CBD5E1]">
                Confidence: {result.confidence}
              </div>
            </div>
          </dl>

          {/* Jupiter Quote Details vs Spot Reference Separation */}
          <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-4 text-xs">
            <div className="font-semibold text-white">Route Quote vs Spot Reference</div>
            <p className="mt-1 text-[#CBD5E1]">{result.quote_preview.note}</p>
            {result.quote_preview.status === "available" && (
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-data text-[11px] text-[#14F195]">
                <span>
                  Quoted output:{" "}
                  {result.quote_preview.out_amount_ui != null
                    ? `${result.quote_preview.out_amount_ui.toLocaleString("en-US")} ${result.symbol}`
                    : `${result.quote_preview.out_amount_atomic} atomic`}
                </span>
                <span>Route: {result.quote_preview.route_labels.join(" -> ") || "Jupiter"}</span>
                <span>Quoted at: {fmtTimestamp(result.quote_preview.quoted_at)}</span>
              </div>
            )}
            <p className="mt-2 border-t border-[#202738] pt-2 text-[11px] text-[#8E98AD]">
              {result.spot_reference_note}
            </p>
          </div>

          {/* PolicyGate Reasons & Warnings */}
          {(result.reasons.length > 0 || result.warnings.length > 0) && (
            <div className="space-y-2 rounded-2xl border border-[#202738] bg-[#0C0F17] p-4 text-xs">
              <div className="font-semibold text-white">
                PolicyGate &amp; Simulator Decisions ({result.policy_decision.action || result.policy_decision.decision})
              </div>
              {result.reasons.map((r, idx) => (
                <div
                  key={`r-${idx}`}
                  className="rounded-xl border border-[#F43F5E]/35 bg-[#2A1219]/70 px-3 py-2 font-data text-[11px] text-[#FDA4AF]"
                >
                  {r}
                </div>
              ))}
              {result.warnings.map((w, idx) => (
                <div
                  key={`w-${idx}`}
                  className="rounded-xl border border-[#F59E0B]/35 bg-[#271E0F]/70 px-3 py-2 text-[11px] text-[#FCD34D]"
                >
                  {w}
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

