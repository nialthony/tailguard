"use client";

import { useEffect, useRef, useState } from "react";

interface PreloaderSplashProps {
  durationMs?: number;
  onComplete?: () => void;
}

export function PreloaderSplash({
  durationMs = 5000,
  onComplete,
}: PreloaderSplashProps) {
  const [progress, setProgress] = useState(0);
  const [exiting, setExiting] = useState(false);
  const [done, setDone] = useState(false);
  const onCompleteRef = useRef(onComplete);
  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  useEffect(() => {
    let rafId = 0;
    let exitTimer: ReturnType<typeof setTimeout> | null = null;
    let doneTimer: ReturnType<typeof setTimeout> | null = null;
    const start = performance.now();

    const step = (now: number) => {
      const elapsed = now - start;
      const t = Math.min(1, elapsed / durationMs);
      // Smooth slight ease-out curve across the full 5.0 seconds
      const eased = 1 - Math.pow(1 - t, 1.35);
      const nextPct = Math.min(100, Math.round(eased * 100));
      setProgress(nextPct);

      if (t >= 1) {
        setProgress(100);
        exitTimer = setTimeout(() => setExiting(true), 120);
        doneTimer = setTimeout(() => {
          setDone(true);
          onCompleteRef.current?.();
        }, 560);
        return;
      }
      rafId = requestAnimationFrame(step);
    };

    rafId = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(rafId);
      if (exitTimer) clearTimeout(exitTimer);
      if (doneTimer) clearTimeout(doneTimer);
    };
  }, [durationMs]);

  if (done) return null;

  return (
    <div
      aria-label="Loading TailGuard"
      role="status"
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center bg-[#0a0b0d] px-6 transition-all duration-500 ease-out ${
        exiting ? "pointer-events-none -translate-y-2 opacity-0" : "opacity-100"
      }`}
    >
      <div className="flex w-full max-w-[360px] flex-col items-center">
        {/* Stacked Grayscale -> Full-Color Logo Reveal synced to 0-100% over 5 seconds */}
        <div className="relative w-[250px] sm:w-[310px]">
          <img
            src="/brand/tailguard-logo-clean.svg"
            alt="TailGuard"
            className="block w-full select-none opacity-25 grayscale"
            draggable={false}
          />
          <img
            src="/brand/tailguard-logo-clean.svg"
            alt=""
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 block w-full select-none"
            style={{
              clipPath: `inset(0 ${100 - progress}% 0 0)`,
            }}
            draggable={false}
          />
        </div>

        {/* Hairline 0-100% progress bar in exact TailGuard logo emerald (#14F195) */}
        <div className="mt-8 w-full">
          <div className="h-[2px] w-full overflow-hidden rounded-full bg-[#1e2025]">
            <div
              className="h-full bg-[#14F195]"
              style={{ width: `${progress}%` }}
            />
          </div>
          <div className="mt-3 flex items-center justify-between font-data text-[11px] tracking-wider text-[#7a818e]">
            <span>LOADING TERMINAL</span>
            <span className="text-[#c9cdd4]">{String(progress).padStart(2, "0")}%</span>
          </div>
        </div>
      </div>
    </div>
  );
}
