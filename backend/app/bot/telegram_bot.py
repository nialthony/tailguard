"""Async Human-in-the-Loop Telegram Bot for TailGuard (zero extra SDK bloat; pure httpx)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.agent.scout import ScoutReport, TailGuardScout
from app.config import settings
from app.engine.forensics import Verdict


def format_report_telegram(report: ScoutReport, blink_base_url: str = "http://localhost:8000") -> str:
    d = report.dossier
    h = report.hedge
    badge = "🟢 ALLOW" if d.verdict == Verdict.ALLOW else (
        "🟡 CAUTION" if d.verdict == Verdict.CAUTION else "🔴 BLOCKED"
    )
    blocks = ", ".join(d.hard_block_reasons) if d.hard_block_reasons else "None"
    blink_url = f"{blink_base_url.rstrip('/')}/api/actions/tailguard/{d.token_address}"

    lines = [
        f"🛡️ *TailGuard Forensic Dossier — {d.symbol}*",
        f"Pool: `{d.pair_name}` ({d.dex})",
        f"Verdict: *{badge}* | Score: *{d.safety_score}/100* ({d.risk_tier.value})",
        "",
        f"• Price: `${d.metrics.price_usd:,.6f}` | Liq: `${d.metrics.liquidity_usd:,.2f}`",
        f"• Non-LP Top 10: `{d.metrics.non_lp_top_10_pct:.1f}%` | Holders: `{d.metrics.holder_count:,}`",
        f"• Sell-Only Top-Trader Flow (no indexed DEX buys): `{d.metrics.zero_cost_dumper_count}` (`${d.metrics.zero_cost_dump_total_usd:,.2f}`)",
        f"• Anomalous Trades: `{d.metrics.anomalous_trade_pct:.1f}%` | 1m Swing: `{d.metrics.ohlcv_1m_volatility_pct:.1f}%`",
        f"• Hard Blocks: `{blocks}`",
        f"• Grounding Audit: `{report.grounding_audit.grounding_score}/100` | Receipts: `{len(d.receipts)} endpoints`",
        "",
        f"🧠 *Agent Brief:* {report.grounding_audit.corrected_summary[:320]}",
        f"🏛️ *RWA Benchmark (Recommendation Only):* Review up to `{h.suggested_hedge_allocation_pct}%` -> `{h.target_name} ({h.target_symbol})` (not executed)",
        f"⚡ *Solana Blink:* {blink_url}",
    ]
    return "\n".join(lines)


class TailGuardTelegramBot:
    """Lightweight async Telegram command handler for TailGuard."""

    def __init__(
        self,
        scout: TailGuardScout,
        token: str | None = None,
        blink_base_url: str = "http://localhost:8000",
    ) -> None:
        self.scout = scout
        self.token = (token or settings.telegram_bot_token).strip()
        self.blink_base_url = blink_base_url
        self._offset = 0

    @property
    def api_base(self) -> str:
        return f"https://api.telegram.org/bot{self.token}"

    async def handle_command(self, text: str, chat_id: int | str | None = None) -> str:
        parts = text.strip().split()
        if not parts:
            return self._help_text()
        cmd = parts[0].lower().split("@")[0]

        if cmd in ("/start", "/help"):
            return self._help_text()

        if cmd == "/scan":
            reports = await self.scout.scan_solana_long_tail(limit=5, use_llm=False)
            if not reports:
                return "No Solana pools returned from CoinGecko right now."
            rows = ["🛡️ *TailGuard Live Solana Long-Tail Scan*\n"]
            for r in reports:
                d = r.dossier
                icon = "🟢" if d.verdict == Verdict.ALLOW else ("🟡" if d.verdict == Verdict.CAUTION else "🔴")
                rows.append(
                    f"{icon} *{d.symbol}* ({d.dex}) — `{d.verdict.value}` {d.safety_score}/100 | "
                    f"Liq `${d.metrics.liquidity_usd:,.0f}` | Sell-Only Flow `${d.metrics.zero_cost_dump_total_usd:,.0f}`\n"
                    f"   CA: `{d.token_address}`"
                )
            rows.append("\nUse `/inspect <token_mint>` for deep Gemini grounded forensics + Blink.")
            return "\n".join(rows)

        if cmd == "/inspect":
            if len(parts) < 2:
                return "Usage: `/inspect <solana_token_mint>`"
            mint = parts[1].strip()
            try:
                report = await self.scout.inspect_token_address(mint, use_llm=True)
                return format_report_telegram(report, self.blink_base_url)
            except Exception as exc:
                return f"❌ Inspection failed for `{mint}`: {exc}"

        if cmd == "/pnl":
            if len(parts) < 2:
                return "Usage: `/pnl <solana_wallet_address>`"
            wallet = parts[1].strip()
            try:
                pnl, _ = await self.scout.cg.get_wallet_pnl(wallet, networks="solana")
                return (
                    f"📊 *Solana Wallet PnL Audit*\n"
                    f"Wallet: `{pnl.wallet_address}`\n"
                    f"• Realized PnL: `${pnl.solana_realized_pnl_usd:,.2f}`\n"
                    f"• Unrealized PnL: `${pnl.solana_unrealized_pnl_usd:,.2f}`\n"
                    f"• Tokens Traded: `{pnl.solana_tokens:,}`"
                )
            except Exception as exc:
                return f"❌ Wallet PnL lookup failed: {exc}"

        if cmd == "/rwa":
            rwas, _ = await self.scout.cg.get_rwa_markets(per_page=10)
            rows = self.scout.rwa_analyzer.build_benchmarks(rwas)[:6]
            lines = ["🏛️ *CoinGecko Tokenized RWA Safe-Haven Benchmarks*\n"]
            for row in rows:
                lines.append(
                    f"• *{row.name} ({row.symbol})* [{row.asset_type}] — "
                    f"`${row.current_price_usd:,.2f}` | 24h `{row.price_change_24h_pct:+.2f}%` | "
                    f"Stability `{row.stability_score}/100`"
                )
            return "\n".join(lines)

        if cmd == "/killswitch":
            allowed_chat = settings.telegram_chat_id.strip()
            if allowed_chat and str(chat_id or "") != allowed_chat:
                return "⛔ Unauthorized chat: `/killswitch` is restricted to the configured operator chat."
            arg = parts[1].lower() if len(parts) > 1 else ""
            if arg in ("on", "true", "1"):
                self.scout.policy_gate.set_kill_switch(True)
                return "🚨 *EMERGENCY KILL-SWITCH ENGAGED.* All TailGuard executions are halted."
            if arg in ("off", "false", "0"):
                self.scout.policy_gate.set_kill_switch(False)
                return "✅ *Kill-switch released.* Standard PolicyGate thresholds active."
            state = "ACTIVE 🚨" if self.scout.policy_gate.policy.kill_switch_active else "OFF ✅"
            return f"Kill-switch is currently *{state}*. Use `/killswitch on` or `/killswitch off`."

        return self._help_text()

    @staticmethod
    def _help_text() -> str:
        return (
            "🛡️ *TailGuard — Guarded Long-Tail & RWA Agent on Solana*\n\n"
            "Commands:\n"
            "• `/scan` — Live Solana long-tail forensic scan (CoinGecko Analyst)\n"
            "• `/inspect <CA>` : Deep dossier + Sell-Only Top-Trader Check + Gemini Brief + Devnet Action\n"
            "• `/pnl <wallet>` — Solana Wallet PnL Audit\n"
            "• `/rwa` — Tokenized Gold/Stock safe-haven benchmarks\n"
            "• `/killswitch on|off` — Emergency PolicyGate kill-switch"
        )

    async def send_message(self, client: httpx.AsyncClient, chat_id: int | str, text: str) -> None:
        await client.post(
            f"{self.api_base}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
        )

    async def run_polling(self) -> None:
        if not self.token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured in .env")
        async with httpx.AsyncClient(timeout=httpx.Timeout(35.0)) as client:
            while True:
                try:
                    resp = await client.get(
                        f"{self.api_base}/getUpdates",
                        params={"offset": self._offset, "timeout": 25},
                    )
                    resp.raise_for_status()
                    updates: list[dict[str, Any]] = resp.json().get("result") or []
                    for upd in updates:
                        self._offset = max(self._offset, int(upd["update_id"]) + 1)
                        msg = upd.get("message") or {}
                        text = msg.get("text") or ""
                        chat_id = (msg.get("chat") or {}).get("id")
                        if chat_id and text.startswith("/"):
                            reply = await self.handle_command(text, chat_id=chat_id)
                            await self.send_message(client, chat_id, reply)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    await asyncio.sleep(3.0)


if __name__ == "__main__":
    bot = TailGuardTelegramBot(TailGuardScout())
    asyncio.run(bot.run_polling())

