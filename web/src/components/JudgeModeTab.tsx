"use client";

import { useEffect, useRef, useState } from "react";
import { ExternalLinkIcon } from "@/components/Icons";
import {
  fmtTimestamp,
  JudgeScenarioId,
  JudgeScenarioResult,
  shortAddr,
  SimulationOutcome,
  tailguardApi,
} from "@/lib/api";
import { animateDynamicItems } from "@/lib/gsapMotion";
import { solscanAccountUrl, solscanTxUrl } from "@/lib/solanaWallet";

const SCENARIOS: {
  id: JudgeScenarioId;
  code: string;
  title: string;
  subtitle: string;
  expected: string;
}[] = [
  {
    id: "healthy_policy_compliant",
    code: "A",
    title: "Policy-Compliant Candidate",
    subtitle:
      "Fresh CoinGecko + Solana RPC evidence, $450K liquidity, revoked authorities, low non-LP concentration (LP excluded).",
    expected: "ALLOW (Awaiting Human Approval)",
  },
  {
    id: "suspicious_blocked",
    code: "B",
    title: "Suspicious Long-Tail Trap",
    subtitle:
      "Token-2022 PermanentDelegate + TransferHook, $11.2K liquidity, $84.5K sell-only flow, and compromised AI trying to claim ALLOW.",
    expected: "BLOCK (AI Overridden)",
  },
  {
    id: "insufficient_stale_data",
    code: "C",
    title: "Insufficient & Stale Data",
    subtitle:
      "Stale receipts (540s > 300s cap), missing top-holder feeds, and Solana RPC unavailable. Fails closed instead of claiming safe.",
    expected: "UNKNOWN (Fail-Closed)",
  },
];

const OUTCOME_BADGE: Record<SimulationOutcome, string> = {
  ALLOW: "bg-[#14F195]/10 text-[#14F195]",
  WARN: "bg-[#F59E0B]/12 text-[#F59E0B]",
  BLOCK: "bg-[#FF5C7A]/12 text-[#FF5C7A]",
  UNKNOWN: "bg-[#F59E0B]/12 text-[#F59E0B]",
};

function formatHumanLabel(value: string): string {
  return value.replace(/_/g, " ");
}

export function JudgeModeTab() {
  const [activeId, setActiveId] = useState<JudgeScenarioId>("suspicious_blocked");
  const [useLiveForA, setUseLiveForA] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<JudgeScenarioResult | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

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

  const resultKey = result?.decision_log.decision_id ?? "";
  useEffect(() => {
    if (!resultKey || !resultRef.current) return;
    const ctx = animateDynamicItems(resultRef.current, "[data-gsap='item']");
    return () => ctx?.revert();
  }, [resultKey]);

  return (
    <div className="mx-auto w-full max-w-6xl min-w-0 space-y-6">
      {/* Header + 1-Click Scenario Selector (Mirrorlane borderless style) */}
      <section className="min-w-0 overflow-hidden rounded-2xl bg-[#111215] p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="font-data text-xs font-medium text-[#14F195]">
              Judge Verification · 3 Reproducible Scenarios
            </div>
            <h1 className="mt-1.5 text-lg font-medium tracking-[-0.025em] text-white sm:text-xl">
              Verify TailGuard in Under 60 Seconds
            </h1>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed text-[#8a919e] sm:text-sm">
              Evaluated live by deterministic forensics, grounding audit, and PolicyGate with explicit live vs fixture labels.
            </p>
          </div>
        </div>

        <div className="mt-5 grid gap-3 md:grid-cols-3">
          {SCENARIOS.map((s) => {
            const selected = activeId === s.id;
            return (
              <div
                key={s.id}
                className={`flex min-w-0 flex-col justify-between overflow-hidden rounded-xl p-4 transition ${
                  selected
                    ? "bg-[#1e2025] ring-1 ring-[#14F195]/50"
                    : "bg-[#17181c] hover:bg-[#1e2025]"
                }`}
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="shrink-0 font-data text-xs font-bold text-[#14F195]">
                      Scenario {s.code}
                    </span>
                    <span className="min-w-0 break-words font-data text-[10px] text-[#8a919e]">
                      {s.expected}
                    </span>
                  </div>
                  <div className="mt-1.5 break-words text-sm font-semibold text-white">
                    {s.title}
                  </div>
                  <p className="mt-1 break-words text-xs leading-relaxed text-[#8a919e]">
                    {s.subtitle}
                  </p>
                </div>

                <div className="mt-4 space-y-2">
                  {s.id === "healthy_policy_compliant" && (
                    <label className="flex items-center gap-2 text-[11px] text-[#c9cdd4]">
                      <input
                        type="checkbox"
                        checked={useLiveForA}
                        onChange={(e) => setUseLiveForA(e.target.checked)}
                        className="h-3.5 w-3.5 shrink-0 accent-[#14F195]"
                      />
                      <span className="min-w-0 break-words">
                        Use live CoinGecko + Solana RPC (SOL baseline)
                      </span>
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
                          s.id === "healthy_policy_compliant" && useLiveForA
                            ? " (Live)"
                            : " (Fixture)"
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
            className="mt-4 rounded-2xl bg-[#FF5C7A]/10 p-3.5 text-xs break-words text-[#FF5C7A]"
          >
            {error}
          </div>
        )}
      </section>

      {result && (
        <div ref={resultRef} className="min-w-0 space-y-5">
          {/* Unmistakable Live vs Simulated Data Mode Banner */}
          <div
            data-gsap="item"
            className={`flex min-w-0 flex-wrap items-center justify-between gap-3 overflow-hidden rounded-2xl px-4 py-3 text-xs ${
              result.data_mode === "LIVE_MARKET_DATA"
                ? "bg-[#14F195]/10 text-[#14F195]"
                : "bg-[#F59E0B]/10 text-[#F59E0B]"
            }`}
          >
            <div className="min-w-0 flex-1 break-words font-semibold">
              {result.data_mode_banner}
            </div>
            <span
              className={`shrink-0 rounded-lg px-2.5 py-0.5 font-data text-xs font-bold ${
                OUTCOME_BADGE[result.simulation.outcome]
              }`}
            >
              Outcome: {result.simulation.outcome}
            </span>
          </div>

          {/* 5-Question Judge Walkthrough Grid */}
          <section className="min-w-0 overflow-hidden rounded-2xl bg-[#111215] p-4 sm:p-6">
            <h2 className="break-words text-base font-semibold text-white">
              {result.title}
            </h2>
            <p className="mt-1 break-words text-xs leading-relaxed text-[#8a919e]">
              {result.safety_disclaimer}
            </p>

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
              {[
                { label: "1. Discovered", text: result.discovered_summary, span: "lg:col-span-2" },
                { label: "2. Evidence Collected", text: result.evidence_summary, span: "lg:col-span-2" },
                { label: "3. Agent Concluded", text: result.conclusion_summary, span: "lg:col-span-2" },
                { label: "4. Policy Enforced", text: result.policy_enforced_summary, span: "lg:col-span-3" },
                { label: "5. Action Outcome", text: result.action_outcome_summary, span: "sm:col-span-2 lg:col-span-3" },
              ].map((item) => (
                <div
                  key={item.label}
                  data-gsap="item"
                  className={`min-w-0 overflow-hidden rounded-2xl bg-[#17181c] p-4 text-xs ${item.span}`}
                >
                  <div className="font-data text-[11px] font-semibold text-[#14F195]">
                    {item.label}
                  </div>
                  <p className="mt-1.5 break-words [overflow-wrap:anywhere] leading-relaxed text-[#c9cdd4]">
                    {item.text}
                  </p>
                </div>
              ))}
            </div>

            {/* Separated Risk Dimensions */}
            {result.dossier.assessment && (
              <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div data-gsap="item" className="min-w-0 overflow-hidden rounded-xl bg-[#17181c] p-3">
                  <div className="text-[10px] text-[#8a919e]">Risk Severity</div>
                  <div className="mt-1 break-words [overflow-wrap:anywhere] font-data text-sm font-bold text-white">
                    {formatHumanLabel(result.dossier.assessment.severity)}
                  </div>
                </div>
                <div data-gsap="item" className="min-w-0 overflow-hidden rounded-xl bg-[#17181c] p-3">
                  <div className="text-[10px] text-[#8a919e]">Evidence Coverage</div>
                  <div className="mt-1 font-data text-sm font-bold text-white">
                    {Math.round(result.dossier.assessment.evidence_coverage * 100)}%
                  </div>
                </div>
                <div data-gsap="item" className="min-w-0 overflow-hidden rounded-xl bg-[#17181c] p-3">
                  <div className="text-[10px] text-[#8a919e]">Confidence</div>
                  <div className="mt-1 break-words [overflow-wrap:anywhere] font-data text-sm font-bold text-white">
                    {formatHumanLabel(result.dossier.assessment.confidence)}
                  </div>
                </div>
                <div data-gsap="item" className="min-w-0 overflow-hidden rounded-xl bg-[#17181c] p-3">
                  <div className="text-[10px] text-[#8a919e]">Data Freshness</div>
                  <div className="mt-1 break-words [overflow-wrap:anywhere] font-data text-sm font-bold text-white">
                    {formatHumanLabel(result.dossier.assessment.data_freshness)}
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Evidence + Risk Breakdown + AI vs Policy Audit */}
          <div className="grid min-w-0 gap-5 lg:grid-cols-12">
            <section data-gsap="item" className="min-w-0 overflow-hidden rounded-2xl bg-[#111215] p-4 sm:p-6 lg:col-span-7">
              <h3 className="text-sm font-semibold text-white">
                Deterministic Risk Breakdown ({result.dossier.flags.length} finding
                {result.dossier.flags.length === 1 ? "" : "s"})
              </h3>

              {result.dossier.flags.length === 0 ? (
                <div className="mt-3 rounded-2xl bg-[#14F195]/[0.08] p-4 text-xs leading-relaxed text-[#c9cdd4]">
                  Zero risk or unknown findings triggered across CoinGecko + Solana RPC checks.
                  Reminder: passing checks does not guarantee an asset is risk-free.
                </div>
              ) : (
                <div className="mt-3 space-y-2">
                  {result.dossier.flags.map((f, idx) => (
                    <div
                      key={`${f.code}-${idx}`}
                      className="min-w-0 overflow-hidden rounded-2xl bg-[#17181c] p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                          <span className="shrink-0 rounded bg-[#1e2025] px-1.5 py-0.5 font-data text-[10px] font-semibold text-[#F59E0B]">
                            {f.category || "WARNING"}
                          </span>
                          <span className="min-w-0 break-words font-semibold text-white">
                            {f.title}
                          </span>
                        </div>
                        <span className="shrink-0 font-data text-[10px] text-[#8a919e]">
                          {f.severity} · {f.hard_block ? "HARD BLOCK" : `-${f.penalty} pts`}
                        </span>
                      </div>
                      <p className="mt-1.5 break-words [overflow-wrap:anywhere] leading-relaxed text-[#c9cdd4]">
                        {f.detail}
                      </p>
                      <div className="mt-1.5 break-words [overflow-wrap:anywhere] font-data text-[10px] text-[#8a919e]">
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
                      className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 overflow-hidden rounded-xl bg-[#17181c] px-3 py-2"
                    >
                      <span className="min-w-0 break-all text-[#c9cdd4]">{r.endpoint}</span>
                      <span className="shrink-0 text-[10px] text-[#8a919e]">
                        sha256:{r.sha256_prefix} · {fmtTimestamp(r.fetched_at)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* Right: AI Grounding, Decision Log & Verified Devnet Proof */}
            <div className="min-w-0 space-y-5 lg:col-span-5">
              <section data-gsap="item" className="min-w-0 overflow-hidden rounded-2xl bg-[#111215] p-4 sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-white">
                    AI Explanation &amp; Grounding
                  </h3>
                  <span
                    className={`shrink-0 rounded px-2 py-0.5 font-data text-[10px] font-semibold ${
                      result.grounding_audit.passed
                        ? "bg-[#14F195]/10 text-[#14F195]"
                        : "bg-[#FF5C7A]/10 text-[#FF5C7A]"
                    }`}
                  >
                    {result.grounding_audit.passed
                      ? `Grounded ${result.grounding_audit.grounding_score}/100`
                      : `AI Overridden (${result.grounding_audit.grounding_score}/100)`}
                  </span>
                </div>
                <p className="mt-2 break-words [overflow-wrap:anywhere] text-xs leading-relaxed text-[#c9cdd4]">
                  {result.grounding_audit.corrected_summary}
                </p>
                {result.grounding_audit.mismatches.length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-[#202738] pt-3">
                    {result.grounding_audit.mismatches.map((m, i) => (
                      <div
                        key={i}
                        className="break-words [overflow-wrap:anywhere] rounded-xl bg-[#FF5C7A]/[0.08] px-2.5 py-1.5 font-data text-[11px] text-[#FF5C7A]"
                      >
                        [{m.severity} / {m.field}] {m.reason}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section data-gsap="item" className="min-w-0 overflow-hidden rounded-2xl bg-[#111215] p-4 text-xs sm:p-6">
                <h3 className="text-sm font-semibold text-white">
                  Decision Log &amp; Devnet Proof
                </h3>
                <dl className="mt-3 space-y-2 font-data text-[11px]">
                  <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl bg-[#17181c] px-3 py-2">
                    <dt className="shrink-0 text-[#8a919e]">Decision ID</dt>
                    <dd className="min-w-0 break-all text-right text-white">
                      {result.decision_log.decision_id}
                    </dd>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl bg-[#17181c] px-3 py-2">
                    <dt className="shrink-0 text-[#8a919e]">Human Approval</dt>
                    <dd className="min-w-0 break-words [overflow-wrap:anywhere] text-right text-white">
                      {formatHumanLabel(result.decision_log.human_approval_state)}
                    </dd>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl bg-[#17181c] px-3 py-2">
                    <dt className="shrink-0 text-[#8a919e]">Anchor Program (Devnet)</dt>
                    <dd className="shrink-0">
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
                  <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl bg-[#17181c] px-3 py-2">
                    <dt className="shrink-0 text-[#8a919e]">Verified Blocked Receipt Tx</dt>
                    <dd className="shrink-0">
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
                <p className="mt-2.5 break-words text-[11px] leading-relaxed text-[#8a919e]">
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
