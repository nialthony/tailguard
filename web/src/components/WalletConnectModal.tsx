"use client";

import { useEffect, useRef, useState } from"react";
import gsap from"gsap";
import { CloseIcon, ExternalLinkIcon } from"@/components/Icons";
import {
  connectInjectedWallet,
  connectViaMobileWalletAdapter,
  getSolanaWalletProvider,
  isMobileDevice,
  phantomBrowseUrl,
  solflareBrowseUrl,
  WalletTransport,
} from"@/lib/solanaWallet";

interface WalletConnectModalProps {
  open: boolean;
  onClose: () => void;
  onConnected: (info: {
    address: string;
    walletName: string;
    transport: WalletTransport;
  }) => void;
}

export function WalletConnectModal({
  open,
  onClose,
  onConnected,
}: WalletConnectModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key ==="Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);

    const prefersReduced =
      typeof window !=="undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!prefersReduced && dialogRef.current) {
      const ctx = gsap.context(() => {
        gsap.fromTo(
          dialogRef.current,
          { opacity: 0, y: 18, scale: 0.975 },
          { opacity: 1, y: 0, scale: 1, duration: 0.54, ease: "power3.out", clearProps: "transform,opacity" }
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

  const detected = getSolanaWalletProvider();
  const mobile = isMobileDevice();

  const handleInjected = async () => {
    setBusy("injected");
    setError(null);
    try {
      const res = await connectInjectedWallet();
      onConnected(res);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message :"Could not connect browser wallet.");
    } finally {
      setBusy(null);
    }
  };

  const handleMwa = async () => {
    setBusy("mwa");
    setError(null);
    try {
      const res = await connectViaMobileWalletAdapter();
      onConnected(res);
      onClose();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          :"Mobile Wallet Adapter connection cancelled or no compatible Android Solana wallet found."
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="wallet-connect-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="w-full max-w-md rounded-2xl bg-[#111215] p-5 shadow-[0_24px_64px_-16px_rgba(0,0,0,0.9)]"
      >
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 id="wallet-connect-title" className="text-base font-semibold text-white">
              Connect Solana Devnet wallet
            </h2>
            <p className="mt-0.5 text-xs text-[#8a919e]">
              Sign real Anchor PolicyGuard PDAs and x402 payments on Solana Devnet.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close connect wallet dialog"
            className="flex h-9 w-9 items-center justify-center rounded-xl text-[#8a919e] hover:bg-[#282b31] hover:text-white"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-2.5">
          {detected && (
            <button
              type="button"
              onClick={handleInjected}
              disabled={busy !== null}
              className="flex min-h-[52px] w-full items-center justify-between rounded-2xl bg-[#14F195] px-4 py-3 text-left text-sm font-semibold text-[#0a0b0d] transition hover:bg-[#2BF5A1] disabled:opacity-50"
            >
              <span>
                {busy ==="injected" ? `Connecting ${detected.name}...`: `Connect ${detected.name}`}
              </span>
              <span className="font-data text-xs">Detected</span>
            </button>
          )}

          {/* Official Solana Mobile Wallet Adapter (Android Chrome / Brave / Seeker) */}
          <button
            type="button"
            onClick={handleMwa}
            disabled={busy !== null}
            className={`flex min-h-[52px] w-full items-center justify-between rounded-2xl px-4 py-3 text-left transition disabled:opacity-50 ${
              mobile && !detected
                ?" bg-[#14F195] text-[#0a0b0d] hover:bg-[#2BF5A1]"
                :" bg-[#17181c] text-white hover:bg-[#282b31]"
            }`}
          >
            <div>
              <div className="text-sm font-semibold">
                {busy ==="mwa" ?"Opening mobile wallet..." :"Mobile Wallet Adapter (MWA)"}
              </div>
              <div
                className={`text-xs ${
                  mobile && !detected ?"text-[#0a0b0d]/80" :"text-[#8a919e]"
                }`}
              >
                Android Phantom, Solflare, Backpack, Seeker
              </div>
            </div>
            <span className="font-data text-[11px] font-semibold">Devnet</span>
          </button>

          {/* Mobile Deep-Link Fallbacks (iOS Safari & Android in-app dApp browser) */}
          <div className="border-t border-[#1e2025] pt-3">
            <div className="mb-2 text-xs text-[#8a919e]">
              On iOS Safari or mobile browser without MWA, open TailGuard inside your wallet app:
            </div>
            <div className="grid grid-cols-2 gap-2">
              <a
                href={phantomBrowseUrl()}
                rel="noreferrer"
                className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl bg-[#17181c] px-3 py-2 text-xs font-semibold text-white transition hover:bg-[#282b31]"
              >
                <span>Open in Phantom</span>
                <ExternalLinkIcon className="h-3 w-3 text-[#8a919e]" />
              </a>
              <a
                href={solflareBrowseUrl()}
                rel="noreferrer"
                className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl bg-[#17181c] px-3 py-2 text-xs font-semibold text-white transition hover:bg-[#282b31]"
              >
                <span>Open in Solflare</span>
                <ExternalLinkIcon className="h-3 w-3 text-[#8a919e]" />
              </a>
            </div>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-3 rounded-xl bg-[#FF5C7A]/10 p-3 text-xs text-[#FF5C7A]"
          >
            {error}
          </div>
        )}
      </div>
    </div>
  );
}

