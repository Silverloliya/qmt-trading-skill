"""SQLite persistence for scanner runs and matched market events."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .config import ScannerConfig
from .models import ScanRun


class ScannerStore:
    """Small WAL-enabled store shared by the scanner process and GUI."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _initialise(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS scan_runs (
                    scan_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    universe_size INTEGER NOT NULL,
                    quick_candidates INTEGER NOT NULL,
                    matched_count INTEGER NOT NULL,
                    errors_json TEXT NOT NULL,
                    config_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scanner_matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scan_id TEXT NOT NULL,
                    detected_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    name TEXT NOT NULL,
                    last_price REAL NOT NULL,
                    change_pct REAL NOT NULL,
                    amount REAL NOT NULL,
                    ma_value REAL NOT NULL,
                    volume_ratio REAL NOT NULL,
                    breakout_level REAL NOT NULL,
                    reasons_json TEXT NOT NULL,
                    FOREIGN KEY (scan_id) REFERENCES scan_runs(scan_id)
                );

                CREATE INDEX IF NOT EXISTS idx_scanner_matches_scan
                ON scanner_matches(scan_id);
                CREATE INDEX IF NOT EXISTS idx_scanner_matches_symbol_time
                ON scanner_matches(symbol, detected_at DESC);
                """
            )

    def record(self, run: ScanRun, config: ScannerConfig) -> None:
        """Atomically save one scan and all of its matches."""
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO scan_runs (
                    scan_id, started_at, finished_at, status, provider,
                    universe_size, quick_candidates, matched_count,
                    errors_json, config_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.scan_id,
                    run.started_at,
                    run.finished_at,
                    run.status,
                    run.provider,
                    run.universe_size,
                    run.quick_candidates,
                    run.matched_count,
                    json.dumps(run.errors, ensure_ascii=False),
                    json.dumps(config.as_dict(), ensure_ascii=False),
                ),
            )
            connection.execute("DELETE FROM scanner_matches WHERE scan_id = ?", (run.scan_id,))
            connection.executemany(
                """
                INSERT INTO scanner_matches (
                    scan_id, detected_at, symbol, name, last_price,
                    change_pct, amount, ma_value, volume_ratio,
                    breakout_level, reasons_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        match.scan_id,
                        match.detected_at,
                        match.symbol,
                        match.name,
                        match.last_price,
                        match.change_pct,
                        match.amount,
                        match.ma_value,
                        match.volume_ratio,
                        match.breakout_level,
                        json.dumps(match.reasons, ensure_ascii=False),
                    )
                    for match in run.matches
                ],
            )

    def latest_run(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM scan_runs ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
        return self._decode_run(row) if row else None

    def latest_matches(self) -> list[dict[str, Any]]:
        latest = self.latest_run()
        if latest is None:
            return []
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM scanner_matches
                WHERE scan_id = ?
                ORDER BY change_pct DESC, amount DESC
                """,
                (latest["scan_id"],),
            ).fetchall()
        return [self._decode_match(row) for row in rows]

    def recent_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM scan_runs ORDER BY started_at DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [self._decode_run(row) for row in rows]

    @staticmethod
    def _decode_run(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["errors"] = json.loads(result.pop("errors_json"))
        result["config"] = json.loads(result.pop("config_json"))
        return result

    @staticmethod
    def _decode_match(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["reasons"] = json.loads(result.pop("reasons_json"))
        return result


__all__ = ["ScannerStore"]
