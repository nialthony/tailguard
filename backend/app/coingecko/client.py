"""Async CoinGecko Analyst API client with TTL cache, retries, and provenance receipts."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from app.coingecko.schemas import (
    OHLCVCandle,
    PoolSnapshot,
    RawDataReceipt,
    RWAAssetSnapshot,
    TokenHolder,
    TokenInfoSnapshot,
    TopTraderSnapshot,
    TradeRecord,
    WalletPnLSnapshot,
    to_float,
    to_int,
)
from app.config import settings


class _CacheEntry:
    __slots__ = ("expires_at", "receipt", "value")

    def __init__(self, value: Any, receipt: RawDataReceipt, ttl: float) -> None:
        self.value = value
        self.receipt = receipt
        self.expires_at = time.monotonic() + ttl


class CoinGeckoAnalystClient:
    """High-reliability async client for CoinGecko Analyst+ Onchain & RWA endpoints."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._api_key = api_key or settings.coingecko_api_key
        self._base_url = (base_url or settings.coingecko_api_base_url).rstrip("/")
        self._is_pro = "pro-api.coingecko.com" in self._base_url
        header_name = "x-cg-pro-api-key" if self._is_pro else "x-cg-demo-api-key"
        self._headers = {
            header_name: self._api_key,
            "Accept": "application/json",
        }
        self._timeout = httpx.Timeout(timeout_seconds)
        self._client: httpx.AsyncClient | None = None
        self._cache: dict[str, _CacheEntry] = {}
        self._inflight: dict[str, asyncio.Task[tuple[Any, RawDataReceipt]]] = {}
        self._semaphore = asyncio.Semaphore(8)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                headers=self._headers,
                timeout=self._timeout,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    @staticmethod
    def _retry_after_seconds(resp: httpx.Response, attempt: int) -> float:
        raw = resp.headers.get("Retry-After")
        if raw:
            try:
                parsed = float(raw.strip())
                if parsed > 0:
                    return min(5.0, max(0.5, parsed))
            except ValueError:
                pass
        return 0.8 * (attempt + 1)

    async def _request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        ttl: float = 30.0,
    ) -> tuple[Any, RawDataReceipt]:
        cache_key = f"{path}?{json.dumps(params or {}, sort_keys=True)}"
        now = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached and cached.expires_at > now:
            return cached.value, cached.receipt

        inflight = self._inflight.get(cache_key)
        if inflight is not None and not inflight.done():
            return await inflight

        async def _execute() -> tuple[Any, RawDataReceipt]:
            client = await self._get_client()
            last_exc: Exception | None = None

            async with self._semaphore:
                for attempt in range(3):
                    t0 = time.perf_counter()
                    try:
                        resp = await client.get(path, params=params)
                        ms = (time.perf_counter() - t0) * 1000
                        if resp.status_code == 429:
                            last_exc = httpx.HTTPStatusError(
                                "CoinGecko HTTP 429 rate limited",
                                request=resp.request,
                                response=resp,
                            )
                            await asyncio.sleep(self._retry_after_seconds(resp, attempt))
                            continue
                        resp.raise_for_status()
                        payload = resp.json()
                        digest = hashlib.sha256(resp.content).hexdigest()[:16]
                        receipt = RawDataReceipt(
                            endpoint=path,
                            fetched_at=datetime.now(UTC),
                            sha256_prefix=digest,
                            status_code=resp.status_code,
                            latency_ms=round(ms, 1),
                        )
                        self._cache[cache_key] = _CacheEntry(payload, receipt, ttl)
                        return payload, receipt
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code < 500:
                            raise
                        last_exc = exc
                        await asyncio.sleep(0.5 * (attempt + 1))
                    except httpx.RequestError as exc:
                        last_exc = exc
                        await asyncio.sleep(0.5 * (attempt + 1))

            raise RuntimeError(f"CoinGecko request failed for {path}: {last_exc}")

        task = asyncio.create_task(_execute())
        self._inflight[cache_key] = task
        try:
            return await task
        finally:
            if self._inflight.get(cache_key) is task:
                self._inflight.pop(cache_key, None)

    # ------------------------------------------------------------------
    # Solana Onchain Pools, Trades, & OHLCV
    # ------------------------------------------------------------------

    async def get_trending_pools(
        self, page: int = 1, duration: str = "1h"
    ) -> tuple[list[PoolSnapshot], RawDataReceipt]:
        path = "/onchain/networks/solana/trending_pools"
        payload, receipt = await self._request(
            path, params={"page": page, "duration": duration}, ttl=25.0
        )
        pools = [PoolSnapshot.from_api(item, source_endpoint=path) for item in payload.get("data", [])]
        return pools, receipt

    async def get_new_pools(self, page: int = 1) -> tuple[list[PoolSnapshot], RawDataReceipt]:
        path = "/onchain/networks/solana/new_pools"
        payload, receipt = await self._request(path, params={"page": page}, ttl=20.0)
        pools = [PoolSnapshot.from_api(item, source_endpoint=path) for item in payload.get("data", [])]
        return pools, receipt

    async def get_token_pools(
        self, token_address: str, page: int = 1
    ) -> tuple[list[PoolSnapshot], RawDataReceipt]:
        path = f"/onchain/networks/solana/tokens/{token_address}/pools"
        payload, receipt = await self._request(path, params={"page": page}, ttl=30.0)
        pools = [PoolSnapshot.from_api(item, source_endpoint=path) for item in payload.get("data", [])]
        return pools, receipt

    async def get_pool_trades(
        self, pool_address: str
    ) -> tuple[list[TradeRecord], RawDataReceipt]:
        path = f"/onchain/networks/solana/pools/{pool_address}/trades"
        payload, receipt = await self._request(path, ttl=20.0)
        trades = [TradeRecord.from_api(item) for item in payload.get("data", [])]
        return trades, receipt

    async def get_pool_ohlcv(
        self,
        pool_address: str,
        timeframe: str = "minute",
        aggregate: int = 1,
        limit: int = 30,
    ) -> tuple[list[OHLCVCandle], RawDataReceipt]:
        path = f"/onchain/networks/solana/pools/{pool_address}/ohlcv/{timeframe}"
        payload, receipt = await self._request(
            path, params={"aggregate": aggregate, "limit": limit}, ttl=30.0
        )
        raw_list = ((payload.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        candles = [
            OHLCVCandle(
                timestamp=to_int(row[0]),
                open=to_float(row[1]),
                high=to_float(row[2]),
                low=to_float(row[3]),
                close=to_float(row[4]),
                volume=to_float(row[5]),
            )
            for row in raw_list
            if len(row) >= 6
        ]
        return candles, receipt

    # ------------------------------------------------------------------
    # Analyst+ Token Security, Holders, Top Traders & Wallet PnL
    # ------------------------------------------------------------------

    async def get_token_info(
        self, token_address: str
    ) -> tuple[TokenInfoSnapshot, RawDataReceipt]:
        path = f"/onchain/networks/solana/tokens/{token_address}/info"
        payload, receipt = await self._request(path, ttl=45.0)
        return TokenInfoSnapshot.from_api(payload), receipt

    async def get_top_holders(
        self, token_address: str, holders: int = 15
    ) -> tuple[list[TokenHolder], RawDataReceipt]:
        path = f"/onchain/networks/solana/tokens/{token_address}/top_holders"
        payload, receipt = await self._request(path, params={"holders": holders}, ttl=45.0)
        items = ((payload.get("data") or {}).get("attributes") or {}).get("holders") or []
        parsed = [
            TokenHolder(
                rank=to_int(h.get("rank")),
                address=h.get("address", ""),
                label=h.get("label"),
                percentage=to_float(h.get("percentage")),
                value_usd=to_float(h.get("value")),
            )
            for h in items
        ]
        return parsed, receipt

    async def get_holders_chart(
        self, token_address: str, days: str = "7"
    ) -> tuple[list[tuple[str, int]], RawDataReceipt]:
        path = f"/onchain/networks/solana/tokens/{token_address}/holders_chart"
        payload, receipt = await self._request(path, params={"days": days}, ttl=120.0)
        raw = ((payload.get("data") or {}).get("attributes") or {}).get("token_holders_list") or []
        series: list[tuple[str, int]] = []
        for entry in raw:
            if isinstance(entry, list) and len(entry) >= 2:
                series.append((str(entry[0]), to_int(entry[1])))
        return series, receipt

    async def get_top_traders(
        self, token_address: str, traders: int = 10
    ) -> tuple[list[TopTraderSnapshot], RawDataReceipt]:
        path = f"/onchain/networks/solana/tokens/{token_address}/top_traders"
        payload, receipt = await self._request(path, params={"traders": traders}, ttl=45.0)
        items = ((payload.get("data") or {}).get("attributes") or {}).get("traders") or []
        return [TopTraderSnapshot.from_api(t) for t in items], receipt

    async def get_wallet_pnl(
        self, wallet_address: str, networks: str = "solana"
    ) -> tuple[WalletPnLSnapshot, RawDataReceipt]:
        path = f"/onchain/wallets/{wallet_address}/pnl"
        payload, receipt = await self._request(path, params={"networks": networks}, ttl=60.0)
        return WalletPnLSnapshot.from_api(payload), receipt

    # ------------------------------------------------------------------
    # Tokenized Stocks, ETFs & Commodities (RWAs)
    # ------------------------------------------------------------------

    async def get_rwa_markets(
        self, per_page: int = 20, page: int = 1
    ) -> tuple[list[RWAAssetSnapshot], RawDataReceipt]:
        path = "/rwas/markets"
        payload, receipt = await self._request(
            path, params={"vs_currency": "usd", "per_page": per_page, "page": page}, ttl=60.0
        )
        items = payload if isinstance(payload, list) else []
        return [RWAAssetSnapshot.from_api(item) for item in items], receipt

    async def get_tokenized_stocks_markets(
        self, per_page: int = 20
    ) -> tuple[list[dict[str, Any]], RawDataReceipt]:
        path = "/coins/markets"
        payload, receipt = await self._request(
            path,
            params={"vs_currency": "usd", "category": "tokenized-stock", "per_page": per_page},
            ttl=60.0,
        )
        return (payload if isinstance(payload, list) else []), receipt

    async def get_canonical_assets(
        self,
    ) -> tuple[dict[str, str], dict[str, float], RawDataReceipt]:
        """Fetches official CoinGecko asset logos and live USD spot prices for core assets."""
        path = "/coins/markets"
        ids = "usd-coin,tether,solana,jupiter-exchange-solana,bonk,pax-gold,berkshire-hathaway-xstock"
        payload, receipt = await self._request(
            path,
            params={"vs_currency": "usd", "ids": ids, "per_page": 20},
            ttl=60.0,
        )
        id_to_symbol = {
            "usd-coin": "USDC",
            "tether": "USDT",
            "solana": "SOL",
            "jupiter-exchange-solana": "JUP",
            "bonk": "BONK",
            "pax-gold": "XAU",
            "berkshire-hathaway-xstock": "BRK.Bx",
        }
        logos: dict[str, str] = {}
        prices_usd: dict[str, float] = {}
        for item in payload if isinstance(payload, list) else []:
            cid = item.get("id", "")
            if cid not in id_to_symbol:
                continue
            sym = id_to_symbol[cid]
            img = item.get("image")
            if isinstance(img, str) and img:
                logos[sym] = img
            price = to_float(item.get("current_price"), 0.0)
            if price > 0:
                prices_usd[sym] = price
        return logos, prices_usd, receipt

    async def get_canonical_logos(self) -> tuple[dict[str, str], RawDataReceipt]:
        """Fetches official CoinGecko asset logos for USDC, USDT, SOL, JUP, BONK, Gold, and Berkshire xStock."""
        logos, _prices, receipt = await self.get_canonical_assets()
        return logos, receipt

