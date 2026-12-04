"use client";

import { useState } from "react";

interface TokenAvatarProps {
  src?: string | null;
  symbol: string;
  size?: number;
  className?: string;
}

export function TokenAvatar({
  src,
  symbol,
  size = 24,
  className = "",
}: TokenAvatarProps) {
  const [failed, setFailed] = useState(false);
  const cleanSrc = src && src.startsWith("http") && !failed ? src : null;
  const initials = (symbol || "?").replace(/[^a-zA-Z0-9]/g, "").slice(0, 2).toUpperCase() || "?";

  if (cleanSrc) {
    return (
      <img
        src={cleanSrc}
        alt={`${symbol} token logo`}
        width={size}
        height={size}
        onError={() => setFailed(true)}
        style={{ width: size, height: size }}
        className={`shrink-0 rounded-full border border-[#202738] bg-[#0C0F17] object-cover ${className}`}
      />
    );
  }

  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size }}
      className={`inline-flex shrink-0 items-center justify-center rounded-full border border-[#2E374E] bg-[#191F2E] font-data text-[10px] font-semibold text-[#CBD5E1] ${className}`}
    >
      {initials}
    </span>
  );
}

