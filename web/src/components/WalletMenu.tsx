"use client";

import { useEffect, useRef, useState } from "react";
import gsap from "gsap";
import { CloseIcon, ExternalLinkIcon, RefreshIcon } from "@/components/Icons";
import { AnchorPolicyState, shortAddr, tailguardApi } from "@/lib/api";
import { solscanAccountUrl } from "@/lib/solanaWallet";

interface WalletMenuProps {
  open: boolean;
  onClose: () => void;
  address: string;
  walletName: string;
  solBalance: number | null;
  onRefreshBalance: () => void;
  onDisconnect: () => void;
  onOpenPolicyTab: () => void;
}

export function WalletMenu({
  open,
  onClose,
  address,
  walletName,
  solBalance,
  onRefreshBalance,
  onDisconnect,
  onOpenPolicyTab,
}: WalletMenuProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const [copied, setCopied] = useState(false);
  const [pdaState, setPdaState] = useState<AnchorPolicyState | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    if (!open || !address) return;
    tailguardApi.getAnchorPolicy(address).then(setPdaState).catch(() => { });
  }, [open, address]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const onPointerDown = (e: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!prefersReduced && panelRef.current) {
      const ctx = gsap.context(() => {
        gsap.fromTo(
          panelRef.current,
          { opacity: 0, y: -10, scale: 0.98 },
          { opacity: 1, y: 0, scale: 1, duration: 0.46, ease: "power3.out", clearProps: "transform,opacity" }
        );
      });
      return () => {
        ctx.revert();
        window.removeEventListener("keydown", onKeyDown);
        document.removeEventListener("mousedown", onPointerDown);
      };
    }

    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [open, onClose]);

  if (!open || !address) return null;

  const handleCopy = () => {
    navigator.clipboard?.writeText(address).catch(() => { });
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    onRefreshBalance();
    try {
      const st = await tailguardApi.getAnchorPolicy(address);
      setPdaState(st);
    } catch {
      // ignore
    } finally {
      setTimeout(() => setRefreshing(false), 350);
    }
  };

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-label="Connected Solana wallet details"
      className="fixed right-3 top-16 z-50 w-[calc(100vw-24px)] max-w-xs rounded-2xl bg-[#111215] p-4 shadow-[0_24px_64px_-16px_rgba(0,0,0,0.9)] sm:absolute sm:right-0 sm:top-12 sm:w-80"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-xs font-semibold text-white">{walletName || "Solana Wallet"}</div>
          <div className="font-data text-[11px] text-[#14F195]">Solana Devnet connected</div>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={handleRefresh}
            aria-label="Refresh Devnet balance and PDA status"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[#8a919e] hover:bg-[#282b31] hover:text-white"
          >
            <RefreshIcon className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close wallet menu"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[#8a919e] hover:bg-[#282b31] hover:text-white"
          >
            <CloseIcon className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Balance & Address */}
      <div className="mt-3 rounded-xl bg-[#17181c] p-3">
        <div className="text-[11px] text-[#8a919e]">Devnet balance</div>
        <div className="mt-0.5 font-data text-lg font-semibold text-white">
          {solBalance !== null ? `${solBalance.toFixed(4)} SOL` : "Loading..."}
        </div>
        <div className="mt-2 flex items-center justify-between gap-2 border-t border-[#1e2025] pt-2">
          <span className="font-data text-xs text-[#c9cdd4]">{shortAddr(address)}</span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="rounded-lg bg-[#111215] px-2 py-1 font-data text-[11px] text-[#c9cdd4] hover:text-[#14F195]"
            >
              {copied ? "Copied" : "Copy"}
            </button>
            <a
              href={solscanAccountUrl(address, "devnet")}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-data text-[11px] text-[#14F195] hover:underline"
            >
              Solscan
              <ExternalLinkIcon className="h-3 w-3" />
            </a>
          </div>
        </div>
      </div>

      {/* Onchain Anchor PolicyConfig PDA status */}
      <div className="mt-3 rounded-xl bg-[#17181c] p-3 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-[#8a919e]">Anchor Policy PDA</span>
          <span
            className={`font-data text-[11px] font-semibold ${pdaState?.onchain_exists ? "text-[#14F195]" : "text-[#F59E0B]"
              }`}
          >
            {pdaState?.onchain_exists ? "Initialized" : "Not initialized"}
          </span>
        </div>
        {pdaState?.onchain_exists && (
          <div className="mt-1 font-data text-[11px] text-[#c9cdd4]">
            Audits: {pdaState.total_audits} · Blocks: {pdaState.total_blocks}
          </div>
        )}
        <button
          type="button"
          onClick={() => {
            onOpenPolicyTab();
            onClose();
          }}
          className="mt-2 w-full rounded-lg bg-[#111215] px-2.5 py-1.5 text-left text-[11px] font-medium text-[#c9cdd4] hover:text-white"
        >
          Manage onchain policy and x402
        </button>
      </div>

      {/* Disconnect CTA */}
      <button
        type="button"
        onClick={() => {
          onDisconnect();
          onClose();
        }}
        className="mt-3 min-h-[42px] w-full rounded-xl bg-[#FF5C7A]/10 px-3 py-2 text-xs font-semibold text-[#FF5C7A] transition hover:bg-[#381620]"
      >
        Disconnect wallet
      </button>
    </div>
  );
}

