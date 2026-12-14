"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { CloseIcon } from "@/components/Icons";

export type TourTabId = "swap" | "explore" | "simulator" | "agent" | "judge" | "redteam" | "x402";

export interface TourStep {
  id: string;
  num: string;
  tab: TourTabId;
  target: "swap_card" | "preflight" | "forensics" | "explore" | "redteam" | "x402";
  eyebrow: string;
  title: string;
  body: string;
  points: { label: string; detail: string }[];
}

export const ONBOARDING_HIDE_DATE_KEY = "tailguard_onboarding_hide_date";

export function getLocalDateKey(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function isOnboardingHiddenToday(): boolean {
  try {
    return window.localStorage.getItem(ONBOARDING_HIDE_DATE_KEY) === getLocalDateKey();
  } catch {
    return false;
  }
}

export const TOUR_STEPS: TourStep[] = [
  {
    id: "discover",
    num: "01",
    tab: "swap",
    target: "swap_card",
    eyebrow: "DISCOVER & SELECT",
    title: "Inspect any Solana long-tail token before capital moves.",
    body: "Choose USDC, SOL, or USDT on the Selling side and pick any live Solana token from the quick switcher, live Radar stream, or by pasting a mint address.",
    points: [
      { label: "Live Auto-Updating Radar", detail: "Streams up to 60 trending and newly launched Solana pools automatically." },
      { label: "No wallet required to audit", detail: "Every forensic check, chart, and simulation runs free before connecting a wallet." },
    ],
  },
  {
    id: "investigate",
    num: "02",
    tab: "swap",
    target: "forensics",
    eyebrow: "DUAL-SOURCE FORENSICS",
    title: "Market evidence cross-checked against Solana RPC.",
    body: "TailGuard combines SHA-256 hashed market receipts (liquidity, non-LP top-10 concentration, sell-only top-trader flow, 1m OHLCV) with direct Solana RPC Token-2022 inspection.",
    points: [
      { label: "Separated Risk Dimensions", detail: "Verdict, severity, evidence coverage, confidence, and data freshness stay distinct." },
      { label: "Fail-Closed UNKNOWN", detail: "Stale or missing feeds never silently pass as safe." },
    ],
  },
  {
    id: "enforce",
    num: "03",
    tab: "swap",
    target: "preflight",
    eyebrow: "DETERMINISTIC POLICYGATE",
    title: "AI explains. Deterministic policy enforces.",
    body: "Every AI brief is checked against raw receipts by GroundingAuditor. Even under prompt injection or numeric hallucination, AI can never weaken or override a BLOCK decision.",
    points: [
      { label: "Hard Spend & Slippage Ceilings", detail: "Enforces per-trade caps, daily caps, 5% max slippage, and kill-switch." },
      { label: "Spot Reference vs Real Quote", detail: "Jupiter routing quotes are only fetched when policy approves, never fabricated." },
    ],
  },
  {
    id: "verify",
    num: "04",
    tab: "swap",
    target: "swap_card",
    eyebrow: "HUMAN APPROVAL & DEVNET PROOF",
    title: "Zero blind signing. Every decision logged.",
    body: "Run the 10-stage autonomous agent workflow, test 10 adversarial Red-Team scenarios, or record immutable audit receipts on Solana Devnet with explicit wallet approval.",
    points: [
      { label: "Judge Mode & Red-Team Lab", detail: "Open Judge or Red-Team in the top bar for reproducible 60-second verification." },
      { label: "Your keys stay yours", detail: "TailGuard never holds funds and never auto-executes Mainnet swaps." },
    ],
  },
];

interface OnboardingTourProps {
  open: boolean;
  stepIndex: number;
  onStepChange: (nextIndex: number) => void;
  onClose: (dontShowToday: boolean) => void;
  onSwitchTab: (tab: TourTabId) => void;
}

export function OnboardingTour({
  open,
  stepIndex,
  onStepChange,
  onClose,
  onSwitchTab,
}: OnboardingTourProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const [dontShowToday, setDontShowToday] = useState(false);

  const step = TOUR_STEPS[stepIndex] ?? TOUR_STEPS[0];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === TOUR_STEPS.length - 1;

  useEffect(() => {
    if (!open) return;
    onSwitchTab(step.tab);
  }, [open, step.tab, onSwitchTab]);

  useEffect(() => {
    if (!open || !panelRef.current) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        panelRef.current,
        { opacity: 0, y: 20, scale: 0.985 },
        { opacity: 1, y: 0, scale: 1, duration: 0.62, ease: "power3.out", clearProps: "transform,opacity" }
      );
    });
    return () => ctx.revert();
  }, [open, stepIndex]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose(dontShowToday);
      } else if (e.key === "ArrowRight") {
        if (isLast) onClose(dontShowToday);
        else onStepChange(stepIndex + 1);
      } else if (e.key === "ArrowLeft" && !isFirst) {
        onStepChange(stepIndex - 1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, stepIndex, isFirst, isLast, dontShowToday, onClose, onStepChange]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-step-title"
      className="fixed inset-0 z-50 flex flex-col justify-between overflow-y-auto bg-[#0a0b0d]/98 px-5 py-6 backdrop-blur-md sm:px-10 sm:py-10"
    >
      {/* Top Bar */}
      <div className="mx-auto flex w-full max-w-4xl items-center justify-between gap-4">
        <img
          src="/brand/tailguard-logo-clean.svg"
          alt="TailGuard"
          className="h-7 w-auto select-none"
          draggable={false}
        />

        <div className="flex items-center gap-4">
          <span className="font-data text-xs text-[#7a818e]">
            {step.num} / 0{TOUR_STEPS.length}
          </span>
          <button
            type="button"
            onClick={() => onClose(dontShowToday)}
            aria-label="Close onboarding"
            className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#17181c] text-[#8a919e] transition hover:bg-[#282b31] hover:text-white"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Center Editorial Content */}
      <div ref={panelRef} className="mx-auto my-auto w-full max-w-3xl py-10">
        {/* Step Progress Hairline */}
        <div className="mb-8 flex items-center gap-2" aria-hidden="true">
          {TOUR_STEPS.map((s, idx) => (
            <button
              key={s.id}
              type="button"
              onClick={() => onStepChange(idx)}
              aria-label={`Go to step ${idx + 1}`}
              className={`h-[3px] flex-1 rounded-full transition-colors ${
                idx <= stepIndex ? "bg-[#14F195]" : "bg-[#1e2025]"
              }`}
            />
          ))}
        </div>

        <div className="font-data text-xs font-medium tracking-wider text-[#14F195]">
          {step.num} · {step.eyebrow}
        </div>

        <h2
          id="onboarding-step-title"
          className="mt-3 text-2xl font-medium tracking-[-0.03em] text-white sm:text-4xl sm:leading-[1.12]"
        >
          {step.title}
        </h2>

        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[#8a919e] sm:text-base">
          {step.body}
        </p>

        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          {step.points.map((pt) => (
            <div key={pt.label} className="rounded-2xl bg-[#111215] p-5">
              <div className="text-sm font-medium text-white">{pt.label}</div>
              <p className="mt-1.5 text-xs leading-relaxed text-[#8a919e]">{pt.detail}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Bottom Controls + Don't Show Again Today */}
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 border-t border-[#1e2025] pt-5 sm:flex-row sm:items-center sm:justify-between">
        <label className="inline-flex cursor-pointer select-none items-center gap-2.5 text-xs text-[#8a919e] hover:text-[#c9cdd4]">
          <input
            type="checkbox"
            checked={dontShowToday}
            onChange={(e) => setDontShowToday(e.target.checked)}
            className="h-4 w-4 rounded accent-[#14F195]"
          />
          <span>Don&apos;t show again today</span>
        </label>

        <div className="flex items-center justify-between gap-2 sm:justify-end">
          <button
            type="button"
            onClick={() => onClose(dontShowToday)}
            className="min-h-[40px] rounded-lg px-3.5 py-2 text-xs font-medium text-[#8a919e] transition hover:bg-[#17181c] hover:text-white"
          >
            Skip
          </button>

          <div className="flex items-center gap-2">
            {!isFirst && (
              <button
                type="button"
                onClick={() => onStepChange(stepIndex - 1)}
                className="min-h-[40px] rounded-lg bg-[#17181c] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#282b31]"
              >
                Back
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                if (isLast) onClose(dontShowToday);
                else onStepChange(stepIndex + 1);
              }}
              className="min-h-[40px] rounded-lg bg-[#14F195] px-5 py-2 text-xs font-semibold text-[#0a0b0d] transition hover:bg-[#2BF5A1]"
            >
              {isLast ? "Enter TailGuard" : "Next"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
