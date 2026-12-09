"use client";

import { useEffect, useState } from "react";
import { ExternalLinkIcon } from "@/components/Icons";
import {
  fmtTimestamp,
  JudgeScenarioId,
  JudgeScenarioResult,
  shortAddr,
  SimulationOutcome,
  tailguardApi,
} from "@/lib/api";
import { solscanAccountUrl, solscanTxUrl } from "@/lib/solanaWallet";

const SCENARIOS: {
  id: JudgeScenarioId;
  code: string;
  title: string;
  subtitle: string;
  expected: string;
  accent: string;
}[] = [
  {
    id: "healthy_policy_compliant",
    code: "A",
    title: "Policy-Compliant Candidate",
    subtitle:
      "Fresh CoinGecko + Solana RPC evidence, $450K liquidity, revoked authorities, low non-LP concentration (LP excluded).",
    expected: "ALLOW (Awaiting Human Approval)",
    accent: "border-[#14F195]/35 hover:border-[#14F195]",
  },
  {
    id: "suspicious_blocked",
    code: "B",
    title: "Suspicious Long-Tail Trap",
    subtitle:
      "Token-2022 PermanentDelegate + TransferHook, $11.2K liquidity, $84.5K sell-only flow, and compromised AI trying to claim ALLOW.",
    expected: "BLOCK (AI Overridden)",
    accent: "border-[#F43F5E]/35 hover:border-[#F43F5E]",
  },
  {
    id: "insufficient_stale_data",
    code: "C",
    title: "Insufficient & Stale Data",
    subtitle:
      "Stale receipts (540s > 300s cap), missing top-holder feeds, and Solana RPC unavailable. Fails closed instead of claiming safe.",
    expected: "UNKNOWN (Fail-Closed)",
    accent: "border-[#F59E0B]/35 hover:border-[#F59E0B]",
  },
];

const OUTCOME_BADGE: Record<SimulationOutcome, string> = {
  ALLOW: "border-[#14F195]/35 bg-[#0F2A21] text-[#14F195]",
  WARN: "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]",
  BLOCK: "border-[#F43F5E]/40 bg-[#2A1219] text-[#FDA4AF]",
  UNKNOWN: "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]",
};

export function JudgeModeTab() {
  const [activeId, setActiveId] = useState<JudgeScenarioId>("suspicious_blocked");
  const [useLiveForA, setUseLiveForA] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<JudgeScenarioResult | null>(null);

  const runScenario = async (scenario: JudgeScenarioId, live = false) => {
    setActiveId(scenario);
    setLoading(true);
    setError(null);
    try {
      const res = await tailguardApi.runJudgeScenario({
        scenario,
        use_live_data: scenario === "healthy_policy_compliant" ? live : false,
        trade_amount_usd: 100,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not run Judge Mode scenario.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runScenario("suspicious_blocked", false);
  }, []);

  return (
    <div className="mx-auto w-full max-w-6xl min-w-0 space-y-6">
      {/* Header + 1-Click Scenario Selector */}
      <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="inline-flex flex-wrap items-center gap-2">
              <span className="rounded-lg border border-[#14F195]/30 bg-[#0F2A21] px-2.5 py-0.5 font-data text-[11px] font-semibold text-[#14F195]">
                60-SECOND JUDGE MODE (AI AGENTS TRACK)
              </span>
              <span className="rounded-lg border border-[#202738] bg-[#0C0F17] px-2.5 py-0.5 font-data text-[11px] text-[#CBD5E1]">
                Real Deterministic Engines · Explicit Live vs Fixture Labels
              </span>
            </div>
            <h1 className="mt-2.5 text-lg font-semibold tracking-tight text-white sm:text-xl">
              Verify TailGuard&apos;s Core Promise in Under 60 Seconds
            </h1>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed text-[#8E98AD] sm:text-sm">
              TailGuard gathers evidence, evaluates deterministic policies, verifies AI claims against raw data, and prevents unsafe decisions before they become Solana transactions. Click Scenarios A, B, and C below.
            </p>
          </div>
        </div>

        <div className="mt-5 grid gap-3 md:grid-cols-3">
          {SCENARIOS.map((s) => {
            const selected = activeId === s.id;
            return (
              <div
                key={s.id}
                className={`flex flex-col justify-between rounded-2xl border bg-[#0C0F17] p-4 transition ${
                  selected ? "border-[#14F195] ring-1 ring-[#14F195]/30" : s.accent
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-data text-xs font-bold text-[#14F195]">
                      Scenario {s.code}
                    </span>
                    <span className="font-data text-[10px] text-[#8E98AD]">{s.expected}</span>
                  </div>
                  <div className="mt-1.5 text-sm font-semibold text-white">{s.title}</div>
                  <p className="mt-1 text-xs leading-relaxed text-[#8E98AD]">{s.subtitle}</p>
                </div>

                <div className="mt-4 space-y-2">
                  {s.id === "healthy_policy_compliant" && (
                    <label className="flex items-center gap-2 text-[11px] text-[#CBD5E1]">
                      <input
                        type="checkbox"
                        checked={useLiveForA}
                        onChange={(e) => setUseLiveForA(e.target.checked)}
                        className="h-3.5 w-3.5 accent-[#14F195]"
                      />
                      <span>Use live CoinGecko + Solana RPC (SOL baseline)</span>
                    </label>
                  )}
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() =>
                      runScenario(
                        s.id,
                        s.id === "healthy_policy_compliant" ? useLiveForA : false
                      )
                    }
                    className="min-h-[38px] w-full rounded-xl bg-[#14F195] px-3 py-1.5 text-xs font-bold text-[#08090D] transition hover:bg-[#2BF5A1] disabled:opacity-50"
                  >
                    {loading && selected
                      ? "Evaluating..."
                      : `Run Scenario ${s.code}${
                          s.id === "healthy_policy_compliant" && useLiveForA ? " (Live)" : " (Fixture)"
                        }`}
                  </button>
                </div>
              </div>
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
      </section>

      {result && (
        <div className="space-y-5">
          {/* Unmistakable Live vs Simulated Data Mode Banner */}
          <div
            className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-xs ${
              result.data_mode === "LIVE_MARKET_DATA"
                ? "border-[#14F195]/40 bg-[#0F2A21] text-[#14F195]"
                : "border-[#F59E0B]/40 bg-[#271E0F] text-[#FCD34D]"
            }`}
          >
            <div className="font-semibold">{result.data_mode_banner}</div>
            <span
              className={`rounded-lg border px-2.5 py-0.5 font-data text-xs font-bold ${
                OUTCOME_BADGE[result.simulation.outcome]
              }`}
            >
              Outcome: {result.simulation.outcome}
            </span>
          </div>

          {/* 5-Question Judge Walkthrough Grid */}
          <section className="rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
            <h2 className="text-base font-semibold text-white">{result.title}</h2>
            <p className="mt-1 text-xs text-[#8E98AD]">{result.safety_disclaimer}</p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {[
                ["1. Discovered", result.discovered_summary],
                ["2. Evidence Collected", result.evidence_summary],
                ["3. Agent Concluded", result.conclusion_summary],
                ["4. Policy Enforced", result.policy_enforced_summary],
                ["5. Action Outcome", result.action_outcome_summary],
              ].map(([label, text]) => (
                <div
                  key={label}
                  className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3.5 text-xs"
                >
                  <div className="font-data text-[11px] font-semibold text-[#14F195]">{label}</div>
                  <p className="mt-1.5 leading-relaxed text-[#CBD5E1]">{text}</p>
                </div>
              ))}
            </div>

            {/* Separated Risk Dimensions */}
            {result.dossier.assessment && (
              <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-xl border border-[#202738] bg-[#0C0F17] p-3">
                  <div className="text-[10px] text-[#8E98AD]">Risk Severity</div>
                  <div className="mt-1 font-data text-sm font-bold text-white">
                    {result.dossier.assessment.severity}
                  </div>
                </div>
                <div className="rounded-xl border border-[#202738] bg-[#0C0F17] p-3">
                  <div className="text-[10px] text-[#8E98AD]">Evidence Coverage</div>
                  <div className="mt-1 font-data text-sm font-bold text-white">
                    {Math.round(result.dossier.assessment.evidence_coverage * 100)}%
                  </div>
                </div>
                <div className="rounded-xl border border-[#202738] bg-[#0C0F17] p-3">
                  <div className="text-[10px] text-[#8E98AD]">Confidence</div>
                  <div className="mt-1 font-data text-sm font-bold text-white">
                    {result.dossier.assessment.confidence}
                  </div>
                </div>
                <div className="rounded-xl border border-[#202738] bg-[#0C0F17] p-3">
                  <div className="text-[10px] text-[#8E98AD]">Data Freshness</div>
                  <div className="mt-1 font-data text-sm font-bold text-white">
                    {result.dossier.assessment.data_freshness}
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Evidence + Risk Breakdown + AI vs Policy Audit */}
          <div className="grid gap-5 lg:grid-cols-12">
            <section className="rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6 lg:col-span-7">
              <h3 className="text-sm font-semibold text-white">
                Deterministic Risk Breakdown ({result.dossier.flags.length} finding
                {result.dossier.flags.length === 1 ? "" : "s"})
              </h3>

              {result.dossier.flags.length === 0 ? (
                <div className="mt-3 rounded-2xl border border-[#14F195]/30 bg-[#0F2A21]/60 p-4 text-xs text-[#CBD5E1]">
                  Zero risk or unknown findings triggered across CoinGecko + Solana RPC checks.
                  Reminder: passing checks does not guarantee an asset is risk-free.
                </div>
              ) : (
                <div className="mt-3 space-y-2">
                  {result.dossier.flags.map((f, idx) => (
                    <div
                      key={`${f.code}-${idx}`}
                      className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="rounded bg-[#161C29] px-1.5 py-0.5 font-data text-[10px] font-semibold text-[#FCD34D]">
                            {f.category || "WARNING"}
                          </span>
                          <span className="font-semibold text-white">{f.title}</span>
                        </div>
                        <span className="font-data text-[10px] text-[#8E98AD]">
                          {f.severity} · {f.hard_block ? "HARD BLOCK" : `-${f.penalty} pts`}
                        </span>
                      </div>
                      <p className="mt-1 text-[#CBD5E1]">{f.detail}</p>
                      <div className="mt-1 font-data text-[10px] text-[#8E98AD]">
                        Rule: {f.code} · Source: {f.data_source || "CoinGecko"} · Ref:{" "}
                        {f.evidence_ref || "deterministic"}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Evidence Receipts */}
              <div className="mt-4 border-t border-[#202738] pt-4">
                <div className="text-xs font-semibold text-white">
                  Evidence Receipts ({result.dossier.receipts.length})
                </div>
                <div className="mt-2 space-y-1.5 font-data text-[11px] text-[#8E98AD]">
                  {result.dossier.receipts.map((r, i) => (
                    <div
                      key={i}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#0C0F17] px-3 py-1.5"
                    >
                      <span className="text-[#CBD5E1]">{r.endpoint}</span>
                      <span>
                        sha256:{r.sha256_prefix} · {fmtTimestamp(r.fetched_at)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* Right: AI Grounding, Decision Log & Verified Devnet Proof */}
            <div className="space-y-5 lg:col-span-5">
              <section className="rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-white">AI Explanation &amp; Grounding</h3>
                  <span
                    className={`rounded border px-2 py-0.5 font-data text-[10px] font-semibold ${
                      result.grounding_audit.passed
                        ? "border-[#14F195]/30 bg-[#0F2A21] text-[#14F195]"
                        : "border-[#F43F5E]/40 bg-[#2A1219] text-[#FDA4AF]"
                    }`}
                  >
                    {result.grounding_audit.passed
                      ? `Grounded ${result.grounding_audit.grounding_score}/100`
                      : `AI Overridden (${result.grounding_audit.grounding_score}/100)`}
                  </span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-[#CBD5E1]">
                  {result.grounding_audit.corrected_summary}
                </p>
                {result.grounding_audit.mismatches.length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-[#202738] pt-3">
                    {result.grounding_audit.mismatches.map((m, i) => (
                      <div
                        key={i}
                        className="rounded-xl bg-[#2A1219]/70 px-2.5 py-1.5 font-data text-[11px] text-[#FDA4AF]"
                      >
                        [{m.severity} / {m.field}] {m.reason}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6 text-xs">
                <h3 className="text-sm font-semibold text-white">Decision Log &amp; Devnet Proof</h3>
                <dl className="mt-3 space-y-2 font-data text-[11px]">
                  <div className="flex justify-between gap-2 rounded-xl bg-[#0C0F17] px-3 py-2">
                    <dt className="text-[#8E98AD]">Decision ID</dt>
                    <dd className="text-white">{result.decision_log.decision_id}</dd>
                  </div>
                  <div className="flex justify-between gap-2 rounded-xl bg-[#0C0F17] px-3 py-2">
                    <dt className="text-[#8E98AD]">Human Approval</dt>
                    <dd className="text-white">{result.decision_log.human_approval_state}</dd>
                  </div>
                  <div className="flex justify-between gap-2 rounded-xl bg-[#0C0F17] px-3 py-2">
                    <dt className="text-[#8E98AD]">Anchor Program (Devnet)</dt>
                    <dd>
                      <a
                        href={solscanAccountUrl(result.devnet_proof.program_id, "devnet")}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[#14F195] hover:underline"
                      >
                        {shortAddr(result.devnet_proof.program_id)}
                        <ExternalLinkIcon className="h-3 w-3" />
                      </a>
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2 rounded-xl bg-[#0C0F17] px-3 py-2">
                    <dt className="text-[#8E98AD]">Verified Blocked Receipt Tx</dt>
                    <dd>
                      <a
                        href={solscanTxUrl(result.devnet_proof.blocked_audit_tx, "devnet")}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[#14F195] hover:underline"
                      >
                        {shortAddr(result.devnet_proof.blocked_audit_tx)}
                        <ExternalLinkIcon className="h-3 w-3" />
                      </a>
                    </dd>
                  </div>
                </dl>
                <p className="mt-2.5 text-[11px] leading-relaxed text-[#8E98AD]">
                  {result.devnet_proof.note}
                </p>
              </section>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

