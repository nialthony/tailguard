"""Tokenized RWA Benchmark & Defensive Hedge Recommendation Analyzer (CoinGecko /rwas/markets)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.coingecko.schemas import RWAAssetSnapshot
from app.engine.forensics import ForensicDossier, RiskTier

# Canonical Solana tokenized RWA / stablecoin mints for Jupiter hedge routing
SOLANA_HEDGE_MINTS: dict[str, dict[str, str]] = {
    "usdc": {
        "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
        "symbol": "USDC",
        "name": "USD Coin",
        "asset_type": "stablecoin",
    },
    "gold": {
        "mint": "AymATz4TCL9sWNEEV9Kvyz45CHVhDZ6kUgjTJPzLpU9P",
        "symbol": "XAUT0 / PAXG-SOL",
        "name": "Tokenized Gold",
        "asset_type": "commodity",
    },
    "brk": {
        "mint": "Xs6B6zawENwAbWVi7w92rjazLuAr5Az59qgWKcNb45x",
        "symbol": "BRK.Bx",
        "name": "Berkshire Hathaway xStock",
        "asset_type": "stock",
    },
    "nvidia": {
        "mint": "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh",
        "symbol": "NVDAx",
        "name": "Nvidia xStock",
        "asset_type": "stock",
    },
    "spy": {
        "mint": "XsoCS1TfEyfFhfvj8EtZ528L3CaKBDBRqRapnBbDF2W",
        "symbol": "SPYx",
        "name": "S&P 500 xStock",
        "asset_type": "etf",
    },
}


class RWABenchmarkRow(BaseModel):
    id: str
    symbol: str
    name: str
    asset_type: str
    image_url: str | None = None
    current_price_usd: float
    market_cap_usd: float
    volume_24h_usd: float
    price_change_24h_pct: float
    intraday_range_pct: float
    stability_score: int = Field(ge=0, le=100)
    solana_mint: str | None = None


class HedgeRecommendation(BaseModel):
    status: str = "recommendation_only"  # recommendation_only (not quoted or executed)
    should_hedge: bool
    suggested_hedge_allocation_pct: int = Field(ge=0, le=100)
    target_rwa_id: str
    target_symbol: str
    target_name: str
    target_image_url: str | None = None
    target_solana_mint: str
    target_price_usd: float
    rationale: str
    rwa_benchmarks: list[RWABenchmarkRow] = Field(default_factory=list)


class RWAHedgeAnalyzer:
    """Ranks CoinGecko tokenized stocks/commodities and computes safe-haven hedge plans."""

    def build_benchmarks(self, rwas: list[RWAAssetSnapshot]) -> list[RWABenchmarkRow]:
        rows: list[RWABenchmarkRow] = []
        for asset in rwas:
            if asset.current_price_usd <= 0:
                continue
            range_pct = (
                ((asset.high_24h_usd - asset.low_24h_usd) / asset.low_24h_usd) * 100.0
                if asset.low_24h_usd > 0 and asset.high_24h_usd >= asset.low_24h_usd
                else abs(asset.price_change_24h_pct)
            )
            # Lower intraday volatility + higher liquidity = higher safe-haven stability score
            vol_penalty = min(55.0, range_pct * 7.5)
            liq_bonus = 15.0 if asset.volume_24h_usd >= 50_000_000 else (
                8.0 if asset.volume_24h_usd >= 10_000_000 else 0.0
            )
            commodity_bonus = 10.0 if asset.asset_type == "commodity" else 0.0
            stability = int(max(10, min(100, round(85.0 - vol_penalty + liq_bonus + commodity_bonus))))

            mint_info = SOLANA_HEDGE_MINTS.get(asset.id.lower())
            rows.append(
                RWABenchmarkRow(
                    id=asset.id,
                    symbol=asset.symbol.upper(),
                    name=asset.name,
                    asset_type=asset.asset_type,
                    image_url=asset.image_url,
                    current_price_usd=round(asset.current_price_usd, 4),
                    market_cap_usd=round(asset.market_cap_usd, 2),
                    volume_24h_usd=round(asset.volume_24h_usd, 2),
                    price_change_24h_pct=round(asset.price_change_24h_pct, 2),
                    intraday_range_pct=round(range_pct, 2),
                    stability_score=stability,
                    solana_mint=mint_info["mint"] if mint_info else None,
                )
            )
        rows.sort(key=lambda r: (r.stability_score, r.volume_24h_usd), reverse=True)
        return rows

    def recommend_hedge(
        self,
        dossier: ForensicDossier,
        rwas: list[RWAAssetSnapshot],
    ) -> HedgeRecommendation:
        benchmarks = self.build_benchmarks(rwas)

        # Prefer highest-stability RWA with a Solana mint (e.g., Gold or SPYx/BRK.Bx), fallback USDC
        routable = [b for b in benchmarks if b.solana_mint]
        chosen = routable[0] if routable else None

        if dossier.risk_tier == RiskTier.CRITICAL:
            should_hedge = True
            alloc_pct = 100
        elif dossier.risk_tier == RiskTier.HIGH:
            should_hedge = True
            alloc_pct = 75
        elif dossier.risk_tier == RiskTier.MEDIUM or dossier.metrics.ohlcv_1m_volatility_pct > 10.0:
            should_hedge = True
            alloc_pct = 40
        else:
            should_hedge = False
            alloc_pct = 15

        if chosen:
            target_id = chosen.id
            target_symbol = chosen.symbol
            target_name = chosen.name
            target_image_url = chosen.image_url
            target_mint = chosen.solana_mint or SOLANA_HEDGE_MINTS["usdc"]["mint"]
            target_price = chosen.current_price_usd
            range_note = f"{chosen.intraday_range_pct:.2f}% 24h range"
        else:
            target_id = "usdc"
            target_symbol = "USDC"
            target_name = "USD Coin"
            target_image_url = None
            target_mint = SOLANA_HEDGE_MINTS["usdc"]["mint"]
            target_price = 1.0
            range_note = "0.01% 24h range"

        rationale = (
            f"Recommendation only (no quote or trade executed): {dossier.symbol} is graded "
            f"{dossier.risk_tier.value} (score {dossier.safety_score}/100, 1m swing "
            f"{dossier.metrics.ohlcv_1m_volatility_pct:.1f}%). Consider reviewing up to "
            f"{alloc_pct}% defensive allocation in {target_name} ({target_symbol}, "
            f"spot ${target_price:,.2f}, {range_note})."
        )

        return HedgeRecommendation(
            status="recommendation_only",
            should_hedge=should_hedge,
            suggested_hedge_allocation_pct=alloc_pct,
            target_rwa_id=target_id,
            target_symbol=target_symbol,
            target_name=target_name,
            target_image_url=target_image_url,
            target_solana_mint=target_mint,
            target_price_usd=target_price,
            rationale=rationale,
            rwa_benchmarks=benchmarks[:8],
        )

