r"""Live diagnostic probe for CoinGecko Analyst API + Pro MCP Server.

Run from `backend/`:
    uv run python scripts/probe_coingecko.py

Reads COINGECKO_API_KEY from `d:\long-tail-hackathon\.env` (never prints the key).
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from rich.console import Console
from rich.table import Table

# Ensure backend/ is on sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import ROOT_DIR, settings  # noqa: E402

console = Console()

# Well-known Solana mainnet mints for fallback testing (JUP, BONK)
FALLBACK_SOL_TOKEN = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


async def timed_get(
    client: httpx.AsyncClient,
    label: str,
    path: str,
    params: dict[str, Any] | None = None,
) -> tuple[str, int | str, float, Any]:
    url = f"{settings.coingecko_api_base_url.rstrip('/')}{path}"
    t0 = time.perf_counter()
    try:
        resp = await client.get(url, params=params)
        ms = (time.perf_counter() - t0) * 1000
        try:
            body = resp.json()
        except Exception:
            body = resp.text[:300]
        return label, resp.status_code, ms, body
    except Exception as exc:
        ms = (time.perf_counter() - t0) * 1000
        return label, f"ERR:{type(exc).__name__}", ms, str(exc)


async def probe_mcp(client: httpx.AsyncClient, url: str, label: str) -> tuple[str, int | str, float, Any]:
    """Verify CoinGecko MCP Streamable-HTTP initialize handshake."""
    headers = {
        **settings.coingecko_headers,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "tailguard-probe", "version": "0.1.0"},
        },
    }
    t0 = time.perf_counter()
    try:
        resp = await client.post(url, headers=headers, json=payload)
        ms = (time.perf_counter() - t0) * 1000
        text = resp.text[:400]
        return label, resp.status_code, ms, text
    except Exception as exc:
        ms = (time.perf_counter() - t0) * 1000
        return label, f"ERR:{type(exc).__name__}", ms, str(exc)


def summarize_payload(data: Any) -> str:
    if isinstance(data, dict):
        if "data" in data and isinstance(data["data"], list):
            n = len(data["data"])
            first_keys = list(data["data"][0].keys())[:4] if n else []
            return f"list[{n}] keys={first_keys}"
        if "data" in data and isinstance(data["data"], dict):
            attrs = data["data"].get("attributes", {})
            attr_keys = list(attrs.keys())[:5] if isinstance(attrs, dict) else []
            return f"obj attrs={attr_keys}"
        return f"dict keys={list(data.keys())[:5]}"
    if isinstance(data, list):
        return f"list[{len(data)}]"
    return str(data)[:80].replace("\n", " ")


async def main() -> int:
    if not settings.coingecko_api_key or settings.coingecko_api_key.startswith("CG-xxxx"):
        console.print(
            "[bold red]COINGECKO_API_KEY belum diisi![/bold red]\n"
            f"Copy [cyan]{ROOT_DIR / '.env.example'}[/cyan] ke [cyan]{ROOT_DIR / '.env'}[/cyan] "
            "lalu masukkan API key asli lu."
        )
        return 1

    console.print(
        f"[bold cyan]TailGuard CoinGecko Analyst + Pro MCP Probe[/bold cyan]\n"
        f"Base URL: [dim]{settings.coingecko_api_base_url}[/dim] | "
        f"MCP URL: [dim]{settings.coingecko_mcp_url}[/dim]\n"
    )

    results: list[tuple[str, int | str, float, Any]] = []
    snapshots: dict[str, Any] = {}

    async with httpx.AsyncClient(
        headers=settings.coingecko_headers,
        timeout=httpx.Timeout(25.0),
    ) as client:
        # 1. Ping
        r_ping = await timed_get(client, "API Ping", "/ping")
        results.append(r_ping)

        # 2. Trending Solana Pools (pick first pool + base token dynamically)
        r_trending = await timed_get(
            client,
            "Solana Trending Pools",
            "/onchain/networks/solana/trending_pools",
            params={"page": 1},
        )
        results.append(r_trending)

        pool_addr = ""
        token_addr = FALLBACK_SOL_TOKEN
        if isinstance(r_trending[3], dict) and r_trending[3].get("data"):
            first_pool = r_trending[3]["data"][0]
            pool_addr = first_pool.get("attributes", {}).get("address", "")
            base_id = (
                first_pool.get("relationships", {})
                .get("base_token", {})
                .get("data", {})
                .get("id", "")
            )
            if base_id.startswith("solana_"):
                token_addr = base_id.removeprefix("solana_")
            snapshots["trending_pool_sample"] = first_pool

        # 3. New Solana Pools
        r_new = await timed_get(
            client,
            "Solana New Pools",
            "/onchain/networks/solana/new_pools",
            params={"page": 1},
        )
        results.append(r_new)

        # 4. Pool Trades + Minute OHLCV
        if pool_addr:
            r_trades = await timed_get(
                client,
                "Pool Recent Trades",
                f"/onchain/networks/solana/pools/{pool_addr}/trades",
            )
            results.append(r_trades)
            if isinstance(r_trades[3], dict) and r_trades[3].get("data"):
                snapshots["trade_sample"] = r_trades[3]["data"][0]

            r_ohlcv = await timed_get(
                client,
                "Pool OHLCV (1m)",
                f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/minute",
                params={"aggregate": 1, "limit": 10},
            )
            results.append(r_ohlcv)
            if isinstance(r_ohlcv[3], dict):
                snapshots["ohlcv_sample"] = r_ohlcv[3]

        # 5. Token Info + Top Holders + Holders Chart + Top Traders (Analyst+)
        r_info = await timed_get(
            client,
            "Token Info & Security",
            f"/onchain/networks/solana/tokens/{token_addr}/info",
        )
        results.append(r_info)
        if isinstance(r_info[3], dict):
            snapshots["token_info_sample"] = r_info[3]

        r_holders = await timed_get(
            client,
            "Token Top Holders (Analyst+)",
            f"/onchain/networks/solana/tokens/{token_addr}/top_holders",
            params={"holders": 10},
        )
        results.append(r_holders)
        if isinstance(r_holders[3], dict):
            snapshots["top_holders_sample"] = r_holders[3]

        r_holders_chart = await timed_get(
            client,
            "Token Holders Chart (Analyst+)",
            f"/onchain/networks/solana/tokens/{token_addr}/holders_chart",
            params={"days": "7"},
        )
        results.append(r_holders_chart)

        r_traders = await timed_get(
            client,
            "Token Top Traders (Analyst+)",
            f"/onchain/networks/solana/tokens/{token_addr}/top_traders",
            params={"traders": 5},
        )
        results.append(r_traders)

        # Pick a real wallet from top_traders to test Wallet PnL
        sample_wallet = ""
        if isinstance(r_traders[3], dict):
            snapshots["top_traders_sample"] = r_traders[3]
            traders_list = (
                r_traders[3].get("data", {}).get("attributes", {}).get("traders", [])
                if isinstance(r_traders[3].get("data"), dict)
                else []
            )
            if traders_list and isinstance(traders_list[0], dict):
                sample_wallet = traders_list[0].get("address", "")

        if sample_wallet:
            r_pnl = await timed_get(
                client,
                "Wallet PnL (Analyst+)",
                f"/onchain/wallets/{sample_wallet}/pnl",
                params={"networks": "solana"},
            )
            results.append(r_pnl)
            if isinstance(r_pnl[3], dict):
                snapshots["wallet_pnl_sample"] = r_pnl[3]

        # 6. Tokenized Stocks & RWAs (Analyst+)
        r_rwas = await timed_get(
            client,
            "RWA Markets (Tokenized Stocks)",
            "/rwas/markets",
            params={"vs_currency": "usd", "per_page": 10, "page": 1},
        )
        results.append(r_rwas)
        if isinstance(r_rwas[3], list) and r_rwas[3]:
            snapshots["rwa_market_sample"] = r_rwas[3][:2]

        # Fallback: CoinGecko category for tokenized stocks / RWA if /rwas/markets differs
        r_cat = await timed_get(
            client,
            "Coins Markets (RWA/xStocks fallback)",
            "/coins/markets",
            params={"vs_currency": "usd", "category": "tokenized-stock", "per_page": 10},
        )
        results.append(r_cat)

        # 7. MCP Server handshakes (Pro + Keyless Public)
        r_mcp_pro = await probe_mcp(client, settings.coingecko_mcp_url, "Pro MCP Initialize")
        results.append(r_mcp_pro)
        r_mcp_pub = await probe_mcp(client, "https://mcp.api.coingecko.com/mcp", "Public MCP Initialize")
        results.append(r_mcp_pub)

    # Render summary table
    table = Table(title="CoinGecko Analyst API & Pro MCP Live Probe")
    table.add_column("Endpoint", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Latency", justify="right")
    table.add_column("Summary", style="dim")

    ok_count = 0
    for label, status, ms, payload in results:
        is_ok = isinstance(status, int) and 200 <= status < 300
        if is_ok:
            ok_count += 1
        status_fmt = f"[green]{status}[/green]" if is_ok else f"[red]{status}[/red]"
        table.add_row(label, status_fmt, f"{ms:.0f} ms", summarize_payload(payload))

    console.print(table)
    console.print(f"\n[bold]Passed:[/bold] {ok_count}/{len(results)} checks")
    console.print(f"[dim]Tested Solana pool: {pool_addr or 'N/A'} | token: {token_addr}[/dim]")

    out_path = ROOT_DIR / "data" / "probe_snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshots, indent=2, default=str), encoding="utf-8")
    console.print(f"[dim]Schema snapshot saved to: {out_path}[/dim]")
    return 0 if ok_count >= 5 else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

