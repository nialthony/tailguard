"use client";

import { useEffect, useState } from "react";

interface PreloaderSplashProps {
  ready?: boolean;
}

export function PreloaderSplash({ ready = false }: PreloaderSplashProps) {
  const [progress, setProgress] = useState(0);
  const [exiting, setExiting] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    let rafId = 0;
    const start = performance.now();
    const minDurationMs = 1250;
    const maxWaitMs = 1900;

    const step = (now: number) => {
      const elapsed = now - start;
      const basePct = Math.min(88, (elapsed / minDurationMs) * 88);

      let nextPct = basePct;
      if (elapsed >= minDurationMs && (ready || elapsed >= maxWaitMs)) {
        const tailProgress = Math.min(1, (elapsed - minDurationMs) / 280);
        nextPct = 88 + tailProgress * 12;
      }

      const rounded = Math.min(100, Math.round(nextPct));
      setProgress(rounded);

      if (rounded >= 100) {
        setTimeout(() => setExiting(true), 160);
        setTimeout(() => setDone(true), 620);
        return;
      }
      rafId = requestAnimationFrame(step);
    };

    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [ready]);

  if (done) return null;

  return (
    <div
      aria-label="Loading TailGuard"
      role="status"
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center bg-[#0a0b0d] px-6 transition-all duration-500 ease-out ${
        exiting ? "pointer-events-none -translate-y-2 opacity-0" : "opacity-100"
      }`}
    >
      <div className="flex w-full max-w-[340px] flex-col items-center">
        {/* Stacked Grayscale -> Full-Color Logo Reveal synced to 0-100% */}
        <div className="relative w-[240px] sm:w-[290px]">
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
              transition: "clip-path 80ms linear",
            }}
            draggable={false}
          />
        </div>

        {/* Hairline 0-100% progress bar in exact TailGuard logo emerald (#14F195) */}
        <div className="mt-7 w-full">
          <div className="h-[2px] w-full overflow-hidden rounded-full bg-[#1e2025]">
            <div
              className="h-full bg-[#14F195] transition-[width] duration-75 ease-linear"
              style={{ width: `${progress}%` }}
            />
          </div>
          <div className="mt-3 flex items-center justify-between font-data text-[11px] tracking-wider text-[#7a818e]">
            <span>INITIALIZING</span>
            <span className="text-[#c9cdd4]">{String(progress).padStart(2, "0")}%</span>
          </div>
        </div>
      </div>
    </div>
  );
}

