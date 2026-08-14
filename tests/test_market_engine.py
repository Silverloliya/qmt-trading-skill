"""Unit tests for the read-only Market Engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from qmt_bridge.market_engine import MarketEngine, normalise_symbols


class FakeMarketClient:
    def health_check(self):
        return {"status": "ok"}

    def get_connection_status(self):
        return {"connected": True}

    def get_major_indices(self):
        return {
            "indices": ["000001.SH"],
            "data": {
                "000001.SH": {
                    "lastPrice": 3200.0,
                    "lastClose": 3168.0,
                    "amount": 123456.0,
                }
            },
        }

    def get_market_snapshot(self, symbols):
        return {
            symbols[0]: {
                "lastPrice": 10.5,
                "lastClose": 10.0,
                "open": 10.1,
                "high": 10.8,
                "low": 9.9,
                "volume": 1000,
                "amount": 10500,
                "bidPrice": [10.49],
                "askPrice": [10.51],
                "time": 123456789,
            }
        }

    def get_batch_stock_name(self, symbols):
        return {symbols[0]: "平安银行"}

    def get_history_ex(self, symbols, **_kwargs):
        return {symbols[0]: [{"open": 10.0, "close": 10.5}]}


def test_normalise_symbols_preserves_order_and_deduplicates() -> None:
    assert normalise_symbols([" 000001.sz ", "600000.SH", "000001.SZ", ""]) == [
        "000001.SZ",
        "600000.SH",
    ]


def test_refresh_builds_normalised_overview() -> None:
    now = datetime(2026, 8, 14, 10, 0, tzinfo=timezone(timedelta(hours=8)))
    overview = MarketEngine(FakeMarketClient(), now=now).refresh(["000001.sz", "600000.SH"])

    assert overview.status == "READY"
    assert overview.fetched_at == now
    assert overview.indices[0].name == "上证指数"
    assert overview.indices[0].change_pct == 1.01
    assert overview.watchlist[0].symbol == "000001.SZ"
    assert overview.watchlist[0].name == "平安银行"
    assert overview.watchlist[0].change_pct == 5.0
    assert overview.watchlist[0].bid1 == 10.49
    assert overview.watchlist[1].data_status == "NO_DATA"


def test_refresh_keeps_partial_data_when_health_check_fails() -> None:
    client = FakeMarketClient()
    client.health_check = lambda: (_ for _ in ()).throw(RuntimeError("offline"))

    overview = MarketEngine(client).refresh(["000001.SZ"])

    assert overview.status == "BRIDGE_DOWN"
    assert overview.watchlist[0].last_price == 10.5
    assert any("offline" in error for error in overview.errors)


def test_get_history_normalises_symbol() -> None:
    history = MarketEngine(FakeMarketClient()).get_history(" 000001.sz ")
    assert history == [{"open": 10.0, "close": 10.5}]


def test_get_quotes_fetches_only_requested_snapshot() -> None:
    quotes = MarketEngine(FakeMarketClient()).get_quotes(["000001.sz", "600000.SH"])

    assert [quote.symbol for quote in quotes] == ["000001.SZ", "600000.SH"]
    assert quotes[0].name == "平安银行"
    assert quotes[0].last_price == 10.5
    assert quotes[1].data_status == "NO_DATA"
