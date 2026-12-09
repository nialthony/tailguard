"""Pydantic v2 models normalized from verified CoinGecko Analyst API responses."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


def to_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else default
    except (TypeError, ValueError):
        return default


def to_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        parsed = float(value)
        return int(parsed) if math.isfinite(parsed) else default
    except (TypeError, ValueError, OverflowError):
        return default


class PoolSnapshot(BaseModel):
    pool_address: str
    name: str
    dex: str = "unknown"
    base_token_address: str = ""
    quote_token_address: str = ""
    base_price_usd: float = 0.0
    quote_price_usd: float = 0.0
    fdv_usd: float = 0.0
    market_cap_usd: float | None = None
    reserve_usd: float = 0.0
    volume_m5_usd: float = 0.0
    volume_h1_usd: float = 0.0
    volume_h24_usd: float = 0.0
    price_change_m5_pct: float = 0.0
    price_change_h1_pct: float = 0.0
    price_change_h24_pct: float = 0.0
    buys_h1: int = 0
    sells_h1: int = 0
    buyers_h1: int = 0
    sellers_h1: int = 0
    pool_created_at: str | None = None
    source_endpoint: str = ""

    @classmethod
    def from_api(cls, item: dict[str, Any], source_endpoint: str = "") -> PoolSnapshot:
        attrs = item.get("attributes") or {}
        rels = item.get("relationships") or {}
        base_id = ((rels.get("base_token") or {}).get("data") or {}).get("id", "")
        quote_id = ((rels.get("quote_token") or {}).get("data") or {}).get("id", "")
        dex_id = ((rels.get("dex") or {}).get("data") or {}).get("id", "unknown")

        vol = attrs.get("volume_usd") or {}
        chg = attrs.get("price_change_percentage") or {}
        tx_h1 = (attrs.get("transactions") or {}).get("h1") or {}

        return cls(
            pool_address=attrs.get("address", ""),
            name=attrs.get("name", "Unknown Pool"),
            dex=dex_id,
            base_token_address=base_id.removeprefix("solana_"),
            quote_token_address=quote_id.removeprefix("solana_"),
            base_price_usd=to_float(attrs.get("base_token_price_usd")),
            quote_price_usd=to_float(attrs.get("quote_token_price_usd")),
            fdv_usd=to_float(attrs.get("fdv_usd")),
            market_cap_usd=to_float(attrs["market_cap_usd"])
            if attrs.get("market_cap_usd") is not None
            else None,
            reserve_usd=to_float(attrs.get("reserve_in_usd")),
            volume_m5_usd=to_float(vol.get("m5")),
            volume_h1_usd=to_float(vol.get("h1")),
            volume_h24_usd=to_float(vol.get("h24")),
            price_change_m5_pct=to_float(chg.get("m5")),
            price_change_h1_pct=to_float(chg.get("h1")),
            price_change_h24_pct=to_float(chg.get("h24")),
            buys_h1=to_int(tx_h1.get("buys")),
            sells_h1=to_int(tx_h1.get("sells")),
            buyers_h1=to_int(tx_h1.get("buyers")),
            sellers_h1=to_int(tx_h1.get("sellers")),
            pool_created_at=attrs.get("pool_created_at"),
            source_endpoint=source_endpoint,
        )


class TradeRecord(BaseModel):
    tx_hash: str
    block_timestamp: str
    wallet_address: str
    kind: str  # "buy" | "sell"
    volume_usd: float
    is_anomalous: bool = False

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> TradeRecord:
        attrs = item.get("attributes") or {}
        return cls(
            tx_hash=attrs.get("tx_hash", ""),
            block_timestamp=attrs.get("block_timestamp", ""),
            wallet_address=attrs.get("tx_from_address", ""),
            kind=attrs.get("kind", "unknown"),
            volume_usd=to_float(attrs.get("volume_in_usd")),
            is_anomalous=bool(attrs.get("is_anomalous", False)),
        )


class OHLCVCandle(BaseModel):
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class TokenHolder(BaseModel):
    rank: int
    address: str
    label: str | None = None
    percentage: float = 0.0
    value_usd: float = 0.0


class TokenInfoSnapshot(BaseModel):
    address: str
    name: str = ""
    symbol: str = ""
    decimals: int = 6
    image_url: str | None = None
    coingecko_coin_id: str | None = None
    gt_score: float = 0.0
    gt_score_details: dict[str, float] = Field(default_factory=dict)
    gt_verified: bool = False
    holder_count: int = 0
    top_10_holder_pct: float = 0.0
    mint_authority: str | None = None
    freeze_authority: str | None = None
    is_honeypot: str | bool = "unknown"
    developer_address: str | None = None
    developer_holding_pct: float | None = None
    launchpad_graduated: bool | None = None
    migrated_pool_address: str | None = None

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> TokenInfoSnapshot:
        attrs = (payload.get("data") or {}).get("attributes") or {}
        holders = attrs.get("holders") or {}
        dist = holders.get("distribution_percentage") or {}
        launchpad = attrs.get("launchpad_details") or {}
        details_raw = attrs.get("gt_score_details") or {}
        details = {k: to_float(v) for k, v in details_raw.items()}

        return cls(
            address=attrs.get("address", ""),
            name=attrs.get("name", ""),
            symbol=attrs.get("symbol", ""),
            decimals=to_int(attrs.get("decimals"), 6),
            image_url=attrs.get("image_url"),
            coingecko_coin_id=attrs.get("coingecko_coin_id"),
            gt_score=to_float(attrs.get("gt_score")),
            gt_score_details=details,
            gt_verified=bool(attrs.get("gt_verified", False)),
            holder_count=to_int(holders.get("count")),
            top_10_holder_pct=to_float(dist.get("top_10")),
            mint_authority=attrs.get("mint_authority"),
            freeze_authority=attrs.get("freeze_authority"),
            is_honeypot=attrs.get("is_honeypot", "unknown"),
            developer_address=attrs.get("developer_address"),
            developer_holding_pct=to_float(attrs["developer_holding_percentage"])
            if attrs.get("developer_holding_percentage") is not None
            else None,
            launchpad_graduated=launchpad.get("completed") if launchpad else None,
            migrated_pool_address=launchpad.get("migrated_destination_pool_address")
            if launchpad
            else None,
        )


class TopTraderSnapshot(BaseModel):
    address: str
    realized_pnl_usd: float = 0.0
    unrealized_pnl_usd: float | None = None
    total_buy_count: int = 0
    total_sell_count: int = 0
    total_buy_usd: float = 0.0
    total_sell_usd: float = 0.0
    explorer_url: str | None = None

    @property
    def is_zero_cost_dumper(self) -> bool:
        """Detects insider/airdrop/dev wallets dumping with zero onchain buy cost."""
        return self.total_buy_count == 0 and self.total_buy_usd <= 1.0 and self.total_sell_usd >= 1000.0

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> TopTraderSnapshot:
        return cls(
            address=item.get("address", ""),
            realized_pnl_usd=to_float(item.get("realized_pnl_usd")),
            unrealized_pnl_usd=to_float(item["unrealized_pnl_usd"])
            if item.get("unrealized_pnl_usd") is not None
            else None,
            total_buy_count=to_int(item.get("total_buy_count")),
            total_sell_count=to_int(item.get("total_sell_count")),
            total_buy_usd=to_float(item.get("total_buy_usd")),
            total_sell_usd=to_float(item.get("total_sell_usd")),
            explorer_url=item.get("explorer_url"),
        )


class WalletPnLSnapshot(BaseModel):
    wallet_address: str
    total_realized_pnl_usd: float = 0.0
    total_unrealized_pnl_usd: float = 0.0
    total_tokens: int = 0
    solana_realized_pnl_usd: float = 0.0
    solana_unrealized_pnl_usd: float = 0.0
    solana_tokens: int = 0

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> WalletPnLSnapshot:
        attrs = (payload.get("data") or {}).get("attributes") or {}
        sol_net = next(
            (n for n in (attrs.get("networks") or []) if n.get("network") == "solana"),
            {},
        )
        return cls(
            wallet_address=attrs.get("wallet_address", ""),
            total_realized_pnl_usd=to_float(attrs.get("total_realized_pnl_usd")),
            total_unrealized_pnl_usd=to_float(attrs.get("total_unrealized_pnl_usd")),
            total_tokens=to_int(attrs.get("total_tokens")),
            solana_realized_pnl_usd=to_float(sol_net.get("realized_pnl_usd")),
            solana_unrealized_pnl_usd=to_float(sol_net.get("unrealized_pnl_usd")),
            solana_tokens=to_int(sol_net.get("tokens")),
        )


class RWAAssetSnapshot(BaseModel):
    id: str
    symbol: str
    name: str
    asset_type: str = "stock"
    image_url: str | None = None
    current_price_usd: float = 0.0
    market_cap_usd: float = 0.0
    volume_24h_usd: float = 0.0
    price_change_24h_pct: float = 0.0
    high_24h_usd: float = 0.0
    low_24h_usd: float = 0.0
    last_updated: str | None = None

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> RWAAssetSnapshot:
        md = item.get("tokenized_market_data") or {}
        return cls(
            id=item.get("id", ""),
            symbol=item.get("symbol", ""),
            name=item.get("name", ""),
            asset_type=item.get("asset_type", "unknown"),
            image_url=item.get("image") if isinstance(item.get("image"), str) else None,
            current_price_usd=to_float(md.get("current_price")),
            market_cap_usd=to_float(md.get("market_cap")),
            volume_24h_usd=to_float(md.get("total_volume")),
            price_change_24h_pct=to_float(md.get("price_change_percentage_24h")),
            high_24h_usd=to_float(md.get("high_24h")),
            low_24h_usd=to_float(md.get("low_24h")),
            last_updated=md.get("last_updated"),
        )


class RawDataReceipt(BaseModel):
    """Cryptographic-style provenance receipt for every CoinGecko call used in an audit."""

    endpoint: str
    fetched_at: datetime
    sha256_prefix: str
    status_code: int = 200
    latency_ms: float = 0.0

