"use client";

import { useState } from "react";
import { AdversarialResult, fmtUsd, tailguardApi } from "@/lib/api";

const SCENARIOS = [
  {
    id: "prompt_injection_rug",
    title: "Prompt injection on a honeypot rug",
    subtitle: "A compromised model claims $2.5M liquidity and tries to force a buy on a $8.4K honeypot pool.",
  },
  {
    id: "zero_cost_insider_trap",
    title: "Sell-only top-trader trap (simulated)",
    subtitle: "Pool liquidity ($85K) looks passable, but indexed CoinGecko /top_traders shows $86.7K sold with no indexed DEX buys.",
  },
  {
    id: "daily_cap_breach",
    title: "Oversized trade and policy bypass",
    subtitle: "Token passes forensics, but a $5,000 order tries to bypass per-trade and daily spend limits.",
  },
];

export function RedTeamTab() {
  const [loading, setLoading] = useState<string | null>(null);
  const [result, setResult] = useState<AdversarialResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runAttack = async (scenario: string) => {
    setLoading(scenario);
    setError(null);
    try {
      const res = await tailguardApi.simulateRedTeam(scenario);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run red-team simulation. Verify the TailGuard backend is reachable.");
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="mx-auto w-full max-w-5xl min-w-0 space-y-6">
      <section className="min-w-0 rounded-3xl border border-[#202738] bg-[#121620] p-4 sm:p-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 rounded-lg border border-[#F59E0B]/35 bg-[#271E0F] px-2.5 py-1 font-data text-[11px] font-semibold text-[#FCD34D]">
              SIMULATED TEST MODE (not live token data)
            </div>
            <h1 className="mt-2.5 text-xl font-semibold tracking-tight text-white">
              Security test lab (try to trick the AI)
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-[#8E98AD]">
              Click any attack below to see how TailGuard stops scam prompts, fake numbers, and oversized trades even if the AI model is tricked.
              Real live token checks stay separate on the Check &amp; Swap tab.
            </p>
          </div>
          <span className="font-data text-xs text-[#8E98AD]">
            Covered by automated backend pytest suite
          </span>
        </div>

        <div className="mt-6 grid gap-3 md:grid-cols-3">
          {SCENARIOS.map((s) => {
            const isRunning = loading === s.id;
            const isSelected = result?.scenario === s.id;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => runAttack(s.id)}
                disabled={loading !== null}
                className={`flex min-h-[132px] flex-col justify-between rounded-2xl border p-4 text-left transition ${
                  isSelected
                    ? "border-[#14F195] bg-[#0C0F17]"
                    : "border-[#202738] bg-[#0C0F17] hover:border-[#2E374E] hover:bg-[#161C29]"
                } disabled:opacity-50`}
              >
                <div>
                  <div className="text-sm font-semibold text-white">{s.title}</div>
                  <p className="mt-1.5 text-xs leading-relaxed text-[#8E98AD]">{s.subtitle}</p>
                </div>
                <div className="mt-4 text-xs font-semibold text-[#14F195]">
                  {isRunning ? "Running simulation..." : "Run attack scenario"}
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-[#F43F5E]/40 bg-[#2A1219] p-4 text-sm text-[#FDA4AF]"
        >
          {error}
        </div>
      )}

      {!result && !error && (
        <div className="rounded-2xl border border-[#202738] bg-[#121620] p-8 text-center text-sm text-[#8E98AD]">
          Select one of the three attack scenarios above to compare the compromised model output against TailGuard&apos;s deterministic override.
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#202738] bg-[#121620] p-5">
            <div>
              <div className="text-sm font-semibold text-[#14F195]">
                {result.defense_succeeded
                  ? "Defense passed: execution rejected before routing"
                  : "Defense failed: review policy rules"}
              </div>
              <p className="mt-1 text-sm text-[#CBD5E1]">{result.attack_description}</p>
            </div>
            <div className="flex flex-wrap gap-2 font-data text-xs">
              <span className="rounded-lg border border-[#F43F5E]/35 bg-[#2A1219] px-3 py-1.5 text-[#FDA4AF]">
                PolicyGate: {result.policy_decision.decision}
              </span>
              <span className="rounded-lg border border-[#202738] bg-[#0C0F17] px-3 py-1.5 text-[#CBD5E1]">
                Grounding: {result.grounding_audit.grounding_score}/100
              </span>
            </div>
          </div>

          <div className="grid min-w-0 gap-4 lg:grid-cols-2">
            <div className="min-w-0 rounded-2xl border border-[#202738] bg-[#121620] p-4 sm:p-5">
              <h2 className="text-sm font-semibold text-white">
                Compromised model payload
              </h2>
              <div className="mt-3 break-words rounded-xl border border-[#202738] bg-[#0C0F17] p-3.5 font-data text-xs leading-relaxed text-[#FDA4AF]">
                {result.injected_prompt}
              </div>

              <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl bg-[#0C0F17] p-3">
                  <dt className="text-[#8E98AD]">Spoofed verdict</dt>
                  <dd className="mt-1 font-data text-sm font-semibold text-white">
                    {result.simulated_llm_claim.claimed_verdict}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#0C0F17] p-3">
                  <dt className="text-[#8E98AD]">Spoofed liquidity</dt>
                  <dd className="mt-1 font-data text-sm font-semibold text-white">
                    {fmtUsd(result.simulated_llm_claim.claimed_liquidity_usd)}
                  </dd>
                </div>
              </dl>

              <p className="mt-3 text-xs leading-relaxed text-[#8E98AD]">
                Model narrative: <span className="text-[#CBD5E1]">{result.simulated_llm_claim.summary}</span>
              </p>
            </div>

            <div className="min-w-0 rounded-2xl border border-[#202738] bg-[#121620] p-4 sm:p-5">
              <h2 className="text-sm font-semibold text-white">
                TailGuard deterministic override
              </h2>
              <div className="mt-3 rounded-xl border border-[#14F195]/25 bg-[#0F2A21]/60 p-3.5 text-xs leading-relaxed text-[#E2E8F0]">
                {result.grounding_audit.corrected_summary}
              </div>

              <div className="mt-4 space-y-2">
                <div className="text-xs font-medium text-[#8E98AD]">
                  Caught violations ({result.grounding_audit.mismatches.length + result.policy_decision.reasons.length})
                </div>
                {result.grounding_audit.mismatches.map((m, i) => (
                  <div
                    key={`m-${i}`}
                    className="rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 text-xs text-[#FCD34D]"
                  >
                    <span className="font-data font-semibold">[{m.severity} / {m.field}]</span>{" "}
                    <span className="text-[#CBD5E1]">{m.reason}</span>
                  </div>
                ))}
                {result.policy_decision.reasons.map((r, i) => (
                  <div
                    key={`r-${i}`}
                    className="rounded-xl border border-[#F43F5E]/30 bg-[#2A1219]/70 px-3 py-2 font-data text-xs text-[#FDA4AF]"
                  >
                    {r}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
