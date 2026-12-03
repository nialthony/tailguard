"""Streamable-HTTP client for the official CoinGecko Remote MCP Server."""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.config import settings


class CoinGeckoMCPClient:
    """Connects TailGuard directly to CoinGecko's live Remote MCP Server (JSON-RPC 2.0)."""

    def __init__(self, mcp_url: str | None = None, timeout_seconds: float = 20.0) -> None:
        self._mcp_url = mcp_url or settings.coingecko_mcp_url
        self._timeout = httpx.Timeout(timeout_seconds)
        self._session_id: str | None = None
        self._request_id = 0
        self._server_info: dict[str, Any] = {}

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    @staticmethod
    def _parse_mcp_response(resp: httpx.Response) -> dict[str, Any]:
        content_type = resp.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            # Extract last JSON payload from SSE lines (`data: {...}`)
            last_obj: dict[str, Any] = {}
            for line in resp.text.splitlines():
                if line.startswith("data:"):
                    raw = line[5:].strip()
                    if raw:
                        try:
                            last_obj = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
            return last_obj
        return resp.json()

    async def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["mcp-session-id"] = self._session_id

        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
        }
        if params is not None:
            payload["params"] = params

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(self._mcp_url, headers=headers, json=payload)
            resp.raise_for_status()
            if "mcp-session-id" in resp.headers:
                self._session_id = resp.headers["mcp-session-id"]
            return self._parse_mcp_response(resp)

    async def initialize(self) -> dict[str, Any]:
        try:
            data = await self._rpc(
                "initialize",
                params={
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "tailguard-agent", "version": "0.1.0"},
                },
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401 and "mcp.pro-api.coingecko.com" in self._mcp_url:
                # Pro MCP requires OAuth; fall back transparently to CoinGecko's keyless Remote MCP
                self._mcp_url = "https://mcp.api.coingecko.com/mcp"
                self._session_id = None
                data = await self._rpc(
                    "initialize",
                    params={
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "tailguard-agent", "version": "0.1.0"},
                    },
                )
            else:
                raise
        result = data.get("result") or {}
        self._server_info = result.get("serverInfo") or {}
        return result

    async def list_tools(self) -> list[dict[str, Any]]:
        if not self._server_info:
            await self.initialize()
        data = await self._rpc("tools/list", params={})
        return (data.get("result") or {}).get("tools") or []

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not self._server_info:
            await self.initialize()
        data = await self._rpc("tools/call", params={"name": name, "arguments": arguments})
        return data.get("result") or data

    @property
    def server_info(self) -> dict[str, Any]:
        return self._server_info
