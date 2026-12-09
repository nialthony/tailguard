"use client";

import { useEffect, useRef } from "react";
import gsap from "gsap";
import { CloseIcon } from "@/components/Icons";

export type TourTabId = "swap" | "explore" | "redteam" | "x402";

export interface TourStep {
  id: string;
  tab: TourTabId;
  target: "swap_card" | "preflight" | "forensics" | "explore" | "redteam" | "x402";
  title: string;
  body: string;
  tip: string;
}

export const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome",
    tab: "swap",
    target: "swap_card",
    title: "1. Pick any Solana token to check",
    body: "TailGuard checks Solana tokens for common rug-pull and scam risks before you buy. Pick a token from the quick list below the swap card, or paste any Solana token address.",
    tip: "Click the token button next to 'Token to check' or tap SOL / any trending pool.",
  },
  {
    id: "preflight",
    tab: "swap",
    target: "forensics",
    title: "2. Read the plain-English safety result",
    body: "Red means high risk and buying is automatically blocked. Yellow means warnings were found. Green means automated checks passed (though crypto always carries risk). Open 'Technical proofs' anytime to inspect charts, AI grounding, and CoinGecko receipts.",
    tip: "Compare an established token like JUP against a high-risk trending pool.",
  },
  {
    id: "wallet",
    tab: "swap",
    target: "preflight",
    title: "3. Connect wallet only when ready",
    body: "You can inspect any token for free without a wallet. Connect a Solana wallet in the top right to fetch a Jupiter swap quote or record an audit receipt on Solana Devnet.",
    tip: "You can reopen this guide anytime by clicking 'How it works' in the top bar.",
  },
];

interface OnboardingTourProps {
  open: boolean;
  stepIndex: number;
  onStepChange: (nextIndex: number) => void;
  onClose: () => void;
  onSwitchTab: (tab: TourTabId) => void;
}

export function OnboardingTour({
  open,
  stepIndex,
  onStepChange,
  onClose,
  onSwitchTab,
}: OnboardingTourProps) {
  const cardRef = useRef<HTMLElement>(null);
  const step = TOUR_STEPS[stepIndex] ?? TOUR_STEPS[0];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === TOUR_STEPS.length - 1;

  useEffect(() => {
    if (!open) return;
    onSwitchTab(step.tab);
  }, [open, step.tab, onSwitchTab]);

  useEffect(() => {
    if (!open || !cardRef.current) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        cardRef.current,
        { opacity: 0, y: 12 },
        { opacity: 1, y: 0, duration: 0.24, ease: "power2.out" }
      );
    });
    return () => ctx.revert();
  }, [open, stepIndex]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowRight") {
        if (isLast) onClose();
        else onStepChange(stepIndex + 1);
      } else if (e.key === "ArrowLeft" && !isFirst) {
        onStepChange(stepIndex - 1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, stepIndex, isFirst, isLast, onClose, onStepChange]);

  if (!open) return null;

  return (
    <aside
      ref={cardRef}
      role="dialog"
      aria-modal="false"
      aria-labelledby="onboarding-step-title"
      className="fixed bottom-20 left-3 right-3 z-40 mx-auto max-w-md rounded-2xl border border-[#2E374E] bg-[#121620] p-4 shadow-[0_24px_64px_-16px_rgba(0,0,0,0.9)] sm:bottom-6 sm:left-auto sm:right-6 sm:mx-0 sm:p-5"
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="font-data text-xs font-semibold text-[#14F195]">
            Step {stepIndex + 1} of {TOUR_STEPS.length}
          </span>
          <div className="flex items-center gap-1" aria-hidden="true">
            {TOUR_STEPS.map((s, idx) => (
              <span
                key={s.id}
                className={`h-1.5 rounded-full transition-all ${
                  idx === stepIndex
                    ? "w-5 bg-[#14F195]"
                    : idx < stepIndex
                    ? "w-2 bg-[#14F195]/45"
                    : "w-2 bg-[#202738]"
                }`}
              />
            ))}
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close onboarding guide"
          className="flex h-8 w-8 items-center justify-center rounded-lg text-[#8E98AD] transition hover:bg-[#191F2E] hover:text-white"
        >
          <CloseIcon className="h-3.5 w-3.5" />
        </button>
      </div>

      <h2 id="onboarding-step-title" className="mt-3 text-sm font-semibold text-white">
        {step.title}
      </h2>
      <p className="mt-1.5 text-xs leading-relaxed text-[#CBD5E1]">{step.body}</p>
      <p className="mt-2.5 rounded-xl border border-[#202738] bg-[#0C0F17] px-3 py-2 text-[11px] text-[#8E98AD]">
        <strong className="text-[#CBD5E1]">Next action:</strong> {step.tip}
      </p>

      <div className="mt-4 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onClose}
          className="min-h-[40px] rounded-xl px-3 py-1.5 text-xs font-medium text-[#8E98AD] transition hover:bg-[#191F2E] hover:text-white"
        >
          Skip tour
        </button>

        <div className="flex items-center gap-2">
          {!isFirst && (
            <button
              type="button"
              onClick={() => onStepChange(stepIndex - 1)}
              className="min-h-[40px] rounded-xl border border-[#202738] bg-[#0C0F17] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:border-[#2E374E] hover:bg-[#191F2E]"
            >
              Back
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              if (isLast) onClose();
              else onStepChange(stepIndex + 1);
            }}
            className="min-h-[40px] rounded-xl bg-[#14F195] px-4 py-1.5 text-xs font-semibold text-[#08090D] transition hover:bg-[#2BF5A1]"
          >
            {isLast ? "Finish" : "Next"}
          </button>
        </div>
      </div>
    </aside>
  );
}

