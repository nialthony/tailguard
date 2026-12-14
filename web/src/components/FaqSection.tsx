"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { ChevronDownIcon } from "@/components/Icons";
import { ensureGsapPlugins, MOTION, prefersReducedMotion } from "@/lib/gsapMotion";

interface FaqItem {
  q: string;
  a: string;
}

const FAQ_ITEMS: FaqItem[] = [
  {
    q: "How does TailGuard protect Solana long-tail swaps?",
    a: "Before any swap quote or transaction is prepared, TailGuard evaluates live market and on-chain evidence through a deterministic ForensicsEngine and PolicyGate. It checks liquidity depth, mint and freeze authorities, Token-2022 dangerous extensions (such as PermanentDelegate and TransferHook), non-LP whale concentration, sell-only top-trader outflow, slippage limits, and spend caps.",
  },
  {
    q: "Where does TailGuard get its evidence?",
    a: "Market telemetry, pool liquidity, 1m OHLCV, holder distribution, top-trader flows, and wallet PnL come from CoinGecko Analyst API and Remote MCP, with every response SHA-256 hashed into a timestamped receipt. Mint authority, freeze authority, and Token-2022 extensions are verified directly via Solana JSON-RPC and cross-checked against CoinGecko for contradictions.",
  },
  {
    q: "Can the AI model override a BLOCK verdict or trade by itself?",
    a: "No. TailGuard strictly separates reasoning from enforcement. The AI model only summarizes findings in plain English and is audited by GroundingAuditor against raw receipts. If the model hallucinates liquidity or receives an indirect prompt injection, GroundingAuditor overrides the narrative and deterministic PolicyGate enforces BLOCK.",
  },
  {
    q: "What does UNKNOWN mean, and why does it pause execution?",
    a: "UNKNOWN means required market or on-chain feeds are missing, rate-limited, stale (older than the 300-second freshness window), or contradictory. TailGuard fails closed rather than silently treating missing data as safe, pausing execution preparation until fresh verified evidence is available.",
  },
  {
    q: "Can I sell SOL or USDT instead of only USDC?",
    a: "Yes. On the Swap & Guard card you can choose USDC, SOL, or USDT as your selling currency. TailGuard converts SOL amounts using live CoinGecko USD pricing to enforce per-trade and daily USD policy caps, then routes exact atomic amounts (9 decimals for SOL, 6 for USDC and USDT) to Jupiter quote preview when policy approves.",
  },
  {
    q: "Does TailGuard hold my funds or auto-execute Mainnet swaps?",
    a: "No. TailGuard never custodies funds, never stores private keys, and never auto-signs Mainnet swaps. Jupiter routes are read-only previews, and on-chain PolicyConfig and AuditReceipt proofs run on Solana Devnet with explicit human wallet approval required for every signature.",
  },
];

function FaqAccordionRow({
  item,
  isOpen,
  onToggle,
}: {
  item: FaqItem;
  isOpen: boolean;
  onToggle: () => void;
}) {
  const answerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = answerRef.current;
    if (!el) return;
    if (prefersReducedMotion()) {
      el.style.height = isOpen ? "auto" : "0px";
      el.style.opacity = isOpen ? "1" : "0";
      return;
    }

    if (isOpen) {
      gsap.killTweensOf(el);
      gsap.fromTo(
        el,
        { height: el.offsetHeight, opacity: 0 },
        {
          height: "auto",
          opacity: 1,
          duration: MOTION.durationAccordion,
          ease: MOTION.ease,
          clearProps: "height",
        }
      );
    } else {
      gsap.killTweensOf(el);
      gsap.to(el, {
        height: 0,
        opacity: 0,
        duration: 0.38,
        ease: "power2.inOut",
      });
    }
  }, [isOpen]);

  return (
    <div data-gsap="faq-row" className="py-4 first:pt-0">
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={onToggle}
        className="flex w-full items-center justify-between gap-4 py-1 text-left transition-colors duration-300 hover:text-[#14F195]"
      >
        <span className="text-[15px] font-medium text-white">{item.q}</span>
        <ChevronDownIcon
          className={`h-4 w-4 shrink-0 text-[#8a919e] transition-transform duration-500 ease-out ${
            isOpen ? "rotate-180 text-[#14F195]" : ""
          }`}
        />
      </button>
      <div
        ref={answerRef}
        style={{ height: isOpen ? "auto" : 0, opacity: isOpen ? 1 : 0 }}
        className="overflow-hidden"
        aria-hidden={!isOpen}
      >
        <p className="pt-2.5 pr-8 text-sm leading-relaxed text-[#8a919e]">{item.a}</p>
      </div>
    </div>
  );
}

export function FaqSection() {
  const [openIndex, setOpenIndex] = useState<number | null>(0);
  const sectionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || prefersReducedMotion()) return;
    ensureGsapPlugins();

    const ctx = gsap.context(() => {
      gsap.fromTo(
        "[data-gsap='faq-intro']",
        { opacity: 0, y: 24 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION.durationSection,
          ease: MOTION.ease,
          clearProps: "transform,opacity",
          scrollTrigger: {
            trigger: el,
            start: "top 88%",
            once: true,
          },
        }
      );

      gsap.fromTo(
        "[data-gsap='faq-row']",
        { opacity: 0, y: 20 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION.durationCard,
          stagger: 0.085,
          ease: MOTION.ease,
          clearProps: "transform,opacity",
          scrollTrigger: {
            trigger: el,
            start: "top 85%",
            once: true,
          },
        }
      );
    }, el);

    return () => ctx.revert();
  }, []);

  return (
    <section
      ref={sectionRef}
      id="how-tailguard-works"
      aria-labelledby="faq-heading"
      className="mx-auto w-full max-w-6xl px-3 pb-16 pt-12 sm:px-6 md:pt-16"
    >
      <div className="border-t border-[#1e2025] pt-12">
        <div className="grid gap-10 lg:grid-cols-12">
          <div data-gsap="faq-intro" className="lg:col-span-4">
            <div className="font-data text-xs text-[#14F195]">FAQ</div>
            <h2
              id="faq-heading"
              className="mt-2 text-2xl font-medium tracking-[-0.03em] text-white sm:text-3xl"
            >
              How TailGuard Works
            </h2>
            <p className="mt-2.5 text-sm leading-relaxed text-[#8a919e]">
              Key details on evidence grounding, policy enforcement, multi-currency quoting, and custody boundaries.
            </p>
          </div>

          <div className="divide-y divide-[#1e2025] lg:col-span-8">
            {FAQ_ITEMS.map((item, idx) => (
              <FaqAccordionRow
                key={item.q}
                item={item}
                isOpen={openIndex === idx}
                onToggle={() => setOpenIndex(openIndex === idx ? null : idx)}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
