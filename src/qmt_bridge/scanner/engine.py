"""Two-stage read-only scanner: snapshots first, technical K-lines second."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from qmt_bridge.market_engine import MarketEngine

from .config import ScannerConfig
from .filters import evaluate_technical_filters, passes_quick_filters
from .models import ScanRun, ScannerMatch
from .storage import ScannerStore


logger = logging.getLogger("qmt_bridge.scanner")
_SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


class MarketScanner:
    """Continuously filter a configured universe without performing trades."""

    def __init__(
        self,
        client: Any,
        config: ScannerConfig,
        store: ScannerStore,
        *,
        now: Callable[[], datetime] | None = None,
    ):
        self.client = client
        self.config = config
        self.store = store
        self.market = MarketEngine(client)
        self._now = now or (lambda: datetime.now(_SHANGHAI_TZ))

    def scan_once(self) -> ScanRun:
        """Run one complete scan, persist it, and return its summary."""
        scan_id = uuid.uuid4().hex
        started = self._timestamp()
        errors: list[str] = []
        matches: list[ScannerMatch] = []
        quick_candidates = 0
        status = "completed"

        try:
            connection = self.client.get_connection_status()
            if not isinstance(connection, dict) or not connection.get("connected"):
                detail = (
                    connection.get("error", "行情源未连接")
                    if isinstance(connection, dict)
                    else "行情源未连接"
                )
                raise RuntimeError(str(detail))

            quotes = self.market.get_quotes(self.config.symbols)
            candidates = [
                quote for quote in quotes if passes_quick_filters(quote, self.config)
            ]
            candidates = candidates[: self.config.max_technical_candidates]
            quick_candidates = len(candidates)

            for quote in candidates:
                try:
                    rows = self.market.get_history(
                        quote.symbol,
                        period="1d",
                        count=self.config.history_count,
                        dividend_type=self.config.history_dividend_type,
                    )
                    technical = evaluate_technical_filters(
                        quote,
                        rows or [],
                        self.config,
                    )
                    if technical.matched:
                        matches.append(
                            ScannerMatch(
                                scan_id=scan_id,
                                detected_at=self._timestamp(),
                                symbol=quote.symbol,
                                name=quote.name,
                                last_price=float(quote.last_price),
                                change_pct=float(quote.change_pct),
                                amount=float(quote.amount),
                                ma_value=technical.ma_value,
                                volume_ratio=technical.volume_ratio,
                                breakout_level=technical.breakout_level,
                                reasons=technical.reasons,
                            )
                        )
                except Exception as exc:
                    errors.append(f"{quote.symbol}: {exc}")
            if errors:
                status = "degraded"
        except Exception as exc:
            status = "failed"
            errors.append(str(exc))

        run = ScanRun(
            scan_id=scan_id,
            started_at=started,
            finished_at=self._timestamp(),
            status=status,
            provider=getattr(self.client, "provider_name", type(self.client).__name__),
            universe_size=len(self.config.symbols),
            quick_candidates=quick_candidates,
            matched_count=len(matches),
            matches=tuple(matches),
            errors=tuple(errors),
        )
        self.store.record(run, self.config)
        logger.info(
            "scan=%s status=%s universe=%d candidates=%d matches=%d errors=%d",
            run.scan_id,
            run.status,
            run.universe_size,
            run.quick_candidates,
            run.matched_count,
            len(run.errors),
        )
        return run

    def run_forever(self) -> None:
        """Scan on a fixed interval until interrupted."""
        logger.info(
            "scanner started: interval=%ss symbols=%d database=%s",
            self.config.interval_seconds,
            len(self.config.symbols),
            self.store.path,
        )
        waiting_for_session = False
        while True:
            if self.config.market_hours_only and not self.is_market_session():
                if not waiting_for_session:
                    logger.info("outside A-share session; scanner is waiting")
                    waiting_for_session = True
                time.sleep(min(self.config.interval_seconds, 60))
                continue
            waiting_for_session = False
            cycle_started = time.monotonic()
            self.scan_once()
            elapsed = time.monotonic() - cycle_started
            time.sleep(max(0.0, self.config.interval_seconds - elapsed))

    @staticmethod
    def is_market_session(value: datetime | None = None) -> bool:
        """Return whether local China time is inside a weekday A-share session."""
        current = value or datetime.now(_SHANGHAI_TZ)
        if current.tzinfo is None:
            current = current.replace(tzinfo=_SHANGHAI_TZ)
        current = current.astimezone(_SHANGHAI_TZ)
        if current.weekday() >= 5:
            return False
        minute = current.hour * 60 + current.minute
        return (9 * 60 + 25 <= minute <= 11 * 60 + 30) or (
            13 * 60 <= minute <= 15 * 60
        )

    def _timestamp(self) -> str:
        value = self._now()
        if value.tzinfo is None:
            value = value.replace(tzinfo=_SHANGHAI_TZ)
        return value.astimezone(_SHANGHAI_TZ).isoformat(timespec="seconds")


__all__ = ["MarketScanner"]
