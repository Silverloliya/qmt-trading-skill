"""Tests for filtering, scanning and SQLite persistence."""

from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory

from qmt_bridge.scanner import MarketScanner, ScannerConfig, ScannerStore


class FakeScannerClient:
    provider_name = "fake-market"

    def get_connection_status(self):
        return {"connected": True}

    def get_market_snapshot(self, symbols):
        return {
            symbol: {
                "name": "测试股票",
                "lastPrice": 12.0,
                "lastClose": 10.0,
                "open": 10.5,
                "high": 12.1,
                "low": 10.4,
                "volume": 3000,
                "amount": 200_000_000,
                "time": "2026-08-14 10:00:00",
            }
            for symbol in symbols
        }

    def get_batch_stock_name(self, symbols):
        return {symbol: "测试股票" for symbol in symbols}

    def get_history_ex(self, symbols, **_kwargs):
        rows = [
            {
                "time": f"2026-07-{day:02d}",
                "open": 9.9,
                "close": 10.0,
                "high": 10.0 + day / 100,
                "low": 9.8,
                "volume": 1000,
            }
            for day in range(1, 16)
        ]
        return {symbol: rows for symbol in symbols}


def test_scanner_matches_and_persists_event() -> None:
    config = ScannerConfig(
        symbols=("000001.SZ",),
        interval_seconds=15,
        min_price=1,
        max_price=100,
        min_change_pct=0,
        max_change_pct=100,
        min_amount=1,
        ma_period=5,
        volume_period=5,
        min_volume_ratio=2,
        breakout_period=5,
        require_breakout=True,
    )
    now = datetime(2026, 8, 14, 10, 0, tzinfo=timezone(timedelta(hours=8)))

    with TemporaryDirectory() as temp_dir:
        store = ScannerStore(f"{temp_dir}/scanner.db")
        run = MarketScanner(
            FakeScannerClient(),
            config,
            store,
            now=lambda: now,
        ).scan_once()

        assert run.status == "completed"
        assert run.quick_candidates == 1
        assert run.matched_count == 1
        assert run.matches[0].volume_ratio == 3.0
        assert "突破 5 日高点" in run.matches[0].reasons

        latest = store.latest_run()
        assert latest is not None
        assert latest["matched_count"] == 1
        matches = store.latest_matches()
        assert matches[0]["symbol"] == "000001.SZ"
        assert "价格站上 MA5" in matches[0]["reasons"]


def test_scanner_records_failed_connection() -> None:
    client = FakeScannerClient()
    client.get_connection_status = lambda: {"connected": False, "error": "offline"}
    config = ScannerConfig(symbols=("000001.SZ",), interval_seconds=15)

    with TemporaryDirectory() as temp_dir:
        store = ScannerStore(f"{temp_dir}/scanner.db")
        run = MarketScanner(client, config, store).scan_once()

        assert run.status == "failed"
        assert run.matched_count == 0
        assert run.errors == ("offline",)
        assert store.latest_run()["status"] == "failed"


def test_market_session_boundaries() -> None:
    china_tz = timezone(timedelta(hours=8))

    assert MarketScanner.is_market_session(datetime(2026, 8, 14, 9, 30, tzinfo=china_tz))
    assert not MarketScanner.is_market_session(datetime(2026, 8, 14, 12, 0, tzinfo=china_tz))
    assert not MarketScanner.is_market_session(datetime(2026, 8, 14, 16, 0, tzinfo=china_tz))
    assert not MarketScanner.is_market_session(datetime(2026, 8, 15, 10, 0, tzinfo=china_tz))
