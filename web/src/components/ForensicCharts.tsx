"use client";

import { fmtUsd, HolderPoint, OHLCVCandle } from "@/lib/api";

interface ForensicChartsProps {
  symbol: string;
  ohlcv: OHLCVCandle[];
  holders: HolderPoint[];
  volatilityPct: number;
  holdersDeltaPct?: number | null;
}

export function ForensicCharts({
  symbol,
  ohlcv,
  holders,
  volatilityPct,
  holdersDeltaPct,
}: ForensicChartsProps) {
  return (
    <div className="mt-4 grid gap-3 sm:grid-cols-2">
      <PriceSparklineCard symbol={symbol} candles={ohlcv} volatilityPct={volatilityPct} />
      <HoldersSparklineCard
        symbol={symbol}
        points={holders}
        holdersDeltaPct={holdersDeltaPct}
      />
    </div>
  );
}

function PriceSparklineCard({
  symbol,
  candles,
  volatilityPct,
}: {
  symbol: string;
  candles: OHLCVCandle[];
  volatilityPct: number;
}) {
  const valid = candles.filter((c) => c.close > 0 && c.high > 0 && c.low > 0);
  if (valid.length < 2) {
    return (
      <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-4">
        <div className="text-xs font-semibold text-white">
          1-minute price swing ({symbol})
        </div>
        <p className="mt-3 text-xs text-[#8E98AD]">
          Not enough 1-minute OHLCV candles returned yet by CoinGecko for this pool.
        </p>
      </div>
    );
  }

  const width = 280;
  const height = 84;
  const padX = 6;
  const padY = 8;

  const minP = Math.min(...valid.map((c) => c.low));
  const maxP = Math.max(...valid.map((c) => c.high));
  const span = maxP - minP || maxP * 0.01 || 1;

  const firstClose = valid[0].close;
  const lastClose = valid[valid.length - 1].close;
  const isUp = lastClose >= firstClose;
  const stroke = isUp ? "#14F195" : "#F43F5E";
  const netPct = firstClose > 0 ? ((lastClose - firstClose) / firstClose) * 100 : 0;

  const xOf = (idx: number) =>
    padX + (idx / Math.max(1, valid.length - 1)) * (width - padX * 2);
  const yOf = (price: number) =>
    padY + (1 - (price - minP) / span) * (height - padY * 2);

  const linePoints = valid.map((c, i) => `${xOf(i).toFixed(1)},${yOf(c.close).toFixed(1)}`).join(" ");

  return (
    <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-4">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-white">
          1m price action ({valid.length} candles)
        </span>
        <span className={`font-data text-xs font-semibold ${isUp ? "text-[#14F195]" : "text-[#FDA4AF]"}`}>
          {netPct >= 0 ? "+" : ""}
          {netPct.toFixed(2)}%
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`1-minute price chart for ${symbol} across ${valid.length} candles`}
        className="mt-2 h-20 w-full"
      >
        {/* High-low wicks per 1m candle */}
        {valid.map((c, i) => {
          const x = xOf(i);
          return (
            <line
              key={c.timestamp || i}
              x1={x}
              x2={x}
              y1={yOf(c.high)}
              y2={yOf(c.low)}
              stroke="#2E374E"
              strokeWidth="1.5"
            />
          );
        })}
        <polyline
          fill="none"
          stroke={stroke}
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
          points={linePoints}
        />
      </svg>

      <div className="mt-1.5 flex items-center justify-between font-data text-[11px] text-[#8E98AD]">
        <span>Low {fmtUsd(minP)}</span>
        <span>Swing {volatilityPct.toFixed(1)}%</span>
        <span>High {fmtUsd(maxP)}</span>
      </div>
    </div>
  );
}

function HoldersSparklineCard({
  symbol,
  points,
  holdersDeltaPct,
}: {
  symbol: string;
  points: HolderPoint[];
  holdersDeltaPct?: number | null;
}) {
  const valid = points.filter((p) => p.count > 0);
  if (valid.length < 2) {
    return (
      <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-4">
        <div className="text-xs font-semibold text-white">
          Unique holders trend ({symbol}, 7d)
        </div>
        <p className="mt-3 text-xs text-[#8E98AD]">
          7-day holder history is not available yet from CoinGecko for newly launched tokens.
        </p>
      </div>
    );
  }

  const width = 280;
  const height = 84;
  const padX = 6;
  const padY = 8;

  const counts = valid.map((p) => p.count);
  const minC = Math.min(...counts);
  const maxC = Math.max(...counts);
  const span = maxC - minC || 1;

  const first = valid[0].count;
  const last = valid[valid.length - 1].count;
  const isGrowing = last >= first;
  const stroke = isGrowing ? "#14F195" : "#F43F5E";
  const delta =
    holdersDeltaPct !== undefined && holdersDeltaPct !== null
      ? holdersDeltaPct
      : first > 0
      ? ((last - first) / first) * 100
      : 0;

  const xOf = (idx: number) =>
    padX + (idx / Math.max(1, valid.length - 1)) * (width - padX * 2);
  const yOf = (val: number) =>
    padY + (1 - (val - minC) / span) * (height - padY * 2);

  const linePoints = valid
    .map((p, i) => `${xOf(i).toFixed(1)},${yOf(p.count).toFixed(1)}`)
    .join(" ");

  return (
    <div className="rounded-2xl border border-[#202738] bg-[#0C0F17] p-4">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-white">
          Holders growth ({valid.length}d, CoinGecko Analyst)
        </span>
        <span
          className={`font-data text-xs font-semibold ${
            isGrowing ? "text-[#14F195]" : "text-[#FDA4AF]"
          }`}
        >
          {delta >= 0 ? "+" : ""}
          {delta.toFixed(1)}%
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Holder count chart for ${symbol} over ${valid.length} days`}
        className="mt-2 h-20 w-full"
      >
        <polyline
          fill="none"
          stroke={stroke}
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
          points={linePoints}
        />
      </svg>

      <div className="mt-1.5 flex items-center justify-between font-data text-[11px] text-[#8E98AD]">
        <span>Start {first.toLocaleString()}</span>
        <span>Latest {last.toLocaleString()}</span>
      </div>
    </div>
  );
}

