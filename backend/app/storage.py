"""Lightweight SQLite persistence layer for Decision Logs, Historical Snapshots, Spend Caps & x402.

Uses Python standard library `sqlite3` (zero extra dependencies).
- Local / Docker / VPS: persists durably to `TAILGUARD_DB_PATH` or `<repo>/data/tailguard.db`.
- Serverless read-only filesystems (e.g., Vercel): falls back cleanly to `/tmp/tailguard.db`
  and reports `persistence_mode="sqlite_tmp_ephemeral"` honestly so cold-start boundaries are visible.
"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import ROOT_DIR


class TailGuardStore:
    """Thread-safe SQLite store for audit history, snapshots, spend tracking, and replay protection."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._lock = threading.Lock()
        self.db_path, self.persistence_mode = self._resolve_db_path(db_path)
        self._init_schema()

    @staticmethod
    def _resolve_db_path(explicit: str | Path | None) -> tuple[Path, str]:
        env_path = (os.environ.get("TAILGUARD_DB_PATH") or "").strip()
        if explicit is not None:
            p = Path(explicit)
            p.parent.mkdir(parents=True, exist_ok=True)
            return p, "sqlite_durable"
        if env_path:
            p = Path(env_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            return p, "sqlite_durable"

        # Try repo data/ directory first; fall back to system temp dir on read-only serverless FS
        preferred = ROOT_DIR / "data" / "tailguard.db"
        try:
            preferred.parent.mkdir(parents=True, exist_ok=True)
            probe = preferred.parent / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return preferred, "sqlite_durable"
        except OSError:
            tmp = Path(tempfile.gettempdir()) / "tailguard.db"
            return tmp, "sqlite_tmp_ephemeral"

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS decision_logs (
                    decision_id TEXT PRIMARY KEY,
                    token_mint TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    deterministic_verdict TEXT NOT NULL,
                    policy_action TEXT NOT NULL,
                    human_approval_state TEXT NOT NULL,
                    tx_signature TEXT,
                    final_verification_status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_decisions_created ON decision_logs(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_decisions_mint ON decision_logs(token_mint, created_at DESC);

                CREATE TABLE IF NOT EXISTS forensic_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token_mint TEXT NOT NULL,
                    pool_address TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    observation_type TEXT NOT NULL,
                    liquidity_usd REAL NOT NULL,
                    volume_h24_usd REAL NOT NULL,
                    price_usd REAL NOT NULL,
                    volatility_1m_pct REAL NOT NULL,
                    holder_count INTEGER NOT NULL,
                    non_lp_top10_pct REAL NOT NULL,
                    safety_score INTEGER NOT NULL,
                    verdict TEXT NOT NULL,
                    risk_tier TEXT NOT NULL,
                    dossier_hash TEXT NOT NULL,
                    findings_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_mint_time ON forensic_snapshots(token_mint, captured_at DESC);

                CREATE TABLE IF NOT EXISTS daily_spend (
                    spend_date TEXT NOT NULL,
                    wallet_key TEXT NOT NULL,
                    spent_usd REAL NOT NULL DEFAULT 0.0,
                    PRIMARY KEY (spend_date, wallet_key)
                );

                CREATE TABLE IF NOT EXISTS x402_redeemed (
                    tx_signature TEXT PRIMARY KEY,
                    redeemed_at TEXT NOT NULL
                );
                """
            )

    # ------------------------------------------------------------------
    # Decision Logs
    # ------------------------------------------------------------------

    def save_decision_log(self, log_dict: dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO decision_logs (
                    decision_id, token_mint, symbol, deterministic_verdict, policy_action,
                    human_approval_state, tx_signature, final_verification_status,
                    created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(decision_id) DO UPDATE SET
                    human_approval_state = excluded.human_approval_state,
                    tx_signature = excluded.tx_signature,
                    final_verification_status = excluded.final_verification_status,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (
                    log_dict["decision_id"],
                    log_dict["token_mint"],
                    log_dict.get("symbol", ""),
                    log_dict["deterministic_verdict"],
                    log_dict.get("policy_action", ""),
                    log_dict["human_approval_state"],
                    log_dict.get("tx_signature"),
                    log_dict["final_verification_status"],
                    log_dict["created_at"],
                    log_dict["updated_at"],
                    json.dumps(log_dict, default=str),
                ),
            )

    def get_decision_log(self, decision_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM decision_logs WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    def list_decision_logs(
        self, *, token_mint: str | None = None, limit: int = 25
    ) -> list[dict[str, Any]]:
        clamped = max(1, min(100, int(limit)))
        with self._lock, self._connect() as conn:
            if token_mint:
                rows = conn.execute(
                    "SELECT payload_json FROM decision_logs WHERE token_mint = ? ORDER BY created_at DESC LIMIT ?",
                    (token_mint, clamped),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM decision_logs ORDER BY created_at DESC LIMIT ?",
                    (clamped,),
                ).fetchall()
            return [json.loads(r["payload_json"]) for r in rows]

    # ------------------------------------------------------------------
    # Historical Forensic Snapshots (Phase 4 & Phase 5/6)
    # ------------------------------------------------------------------

    def record_snapshot(
        self,
        *,
        token_mint: str,
        pool_address: str,
        symbol: str,
        captured_at: str,
        observation_type: str,
        liquidity_usd: float,
        volume_h24_usd: float,
        price_usd: float,
        volatility_1m_pct: float,
        holder_count: int,
        non_lp_top10_pct: float,
        safety_score: int,
        verdict: str,
        risk_tier: str,
        dossier_hash: str,
        findings: list[str],
    ) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO forensic_snapshots (
                    token_mint, pool_address, symbol, captured_at, observation_type,
                    liquidity_usd, volume_h24_usd, price_usd, volatility_1m_pct,
                    holder_count, non_lp_top10_pct, safety_score, verdict, risk_tier,
                    dossier_hash, findings_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    token_mint,
                    pool_address,
                    symbol,
                    captured_at,
                    observation_type,
                    liquidity_usd,
                    volume_h24_usd,
                    price_usd,
                    volatility_1m_pct,
                    holder_count,
                    non_lp_top10_pct,
                    safety_score,
                    verdict,
                    risk_tier,
                    dossier_hash,
                    json.dumps(findings),
                ),
            )
            return int(cur.lastrowid or 0)

    def get_snapshots(self, token_mint: str, *, limit: int = 30) -> list[dict[str, Any]]:
        clamped = max(1, min(100, int(limit)))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, token_mint, pool_address, symbol, captured_at, observation_type,
                       liquidity_usd, volume_h24_usd, price_usd, volatility_1m_pct,
                       holder_count, non_lp_top10_pct, safety_score, verdict, risk_tier,
                       dossier_hash, findings_json
                FROM forensic_snapshots
                WHERE token_mint = ?
                ORDER BY captured_at ASC, id ASC
                LIMIT ?
                """,
                (token_mint, clamped),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["findings"] = json.loads(item.pop("findings_json") or "[]")
                out.append(item)
            return out

    # ------------------------------------------------------------------
    # Persistent Daily Spend & x402 Replay Protection
    # ------------------------------------------------------------------

    def get_daily_spend(self, spend_date: str, wallet_key: str = "global") -> float:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT spent_usd FROM daily_spend WHERE spend_date = ? AND wallet_key = ?",
                (spend_date, wallet_key),
            ).fetchone()
            return round(float(row["spent_usd"]), 2) if row else 0.0

    def add_daily_spend(self, spend_date: str, amount_usd: float, wallet_key: str = "global") -> float:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_spend (spend_date, wallet_key, spent_usd)
                VALUES (?, ?, ?)
                ON CONFLICT(spend_date, wallet_key) DO UPDATE SET
                    spent_usd = spent_usd + excluded.spent_usd
                """,
                (spend_date, wallet_key, float(amount_usd)),
            )
            row = conn.execute(
                "SELECT spent_usd FROM daily_spend WHERE spend_date = ? AND wallet_key = ?",
                (spend_date, wallet_key),
            ).fetchone()
            return round(float(row["spent_usd"]), 2) if row else 0.0

    def is_x402_redeemed(self, tx_signature: str) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM x402_redeemed WHERE tx_signature = ?",
                (tx_signature,),
            ).fetchone()
            return row is not None

    def mark_x402_redeemed(self, tx_signature: str) -> None:
        now = datetime.now(UTC).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO x402_redeemed (tx_signature, redeemed_at) VALUES (?, ?)",
                (tx_signature, now),
            )

