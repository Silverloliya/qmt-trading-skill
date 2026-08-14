"""Read-only market data aggregation for dashboards and future event engines.

The first version deliberately uses REST snapshots.  It keeps API access and
normalisation out of Streamlit so a WebSocket-backed cache can replace the
transport later without changing the GUI contract.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable


# China has used UTC+8 without daylight saving time since 1991.  A fixed offset
# keeps the base package dependency-free and also works on Windows installs
# where the IANA tzdata database may not be present.
_SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

_INDEX_NAMES = {
    "000001.SH": "上证指数",
    "399001.SZ": "深证成指",
    "399006.SZ": "创业板指",
    "000300.SH": "沪深300",
    "000016.SH": "上证50",
    "000905.SH": "中证500",
    "000852.SH": "中证1000",
}


def _number(value: Any) -> float | None:
    """Convert a QMT scalar to float while preserving missing values."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_number(data: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _number(data.get(key))
        if value is not None:
            return value
    return None


def _first_level(data: dict[str, Any], list_key: str, *scalar_keys: str) -> float | None:
    levels = data.get(list_key)
    if isinstance(levels, (list, tuple)) and levels:
        value = _number(levels[0])
        if value is not None:
            return value
    return _first_number(data, *scalar_keys)


def normalise_symbols(symbols: Iterable[str]) -> list[str]:
    """Trim, uppercase and de-duplicate symbols while preserving order."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in symbols:
        if raw is None:
            continue
        symbol = str(raw).strip().upper()
        if symbol and symbol not in seen:
            seen.add(symbol)
            result.append(symbol)
    return result


@dataclass(frozen=True)
class MarketQuote:
    """Normalised subset of a QMT full-tick snapshot."""

    symbol: str
    name: str = ""
    last_price: float | None = None
    previous_close: float | None = None
    change: float | None = None
    change_pct: float | None = None
    open_price: float | None = None
    high_price: float | None = None
    low_price: float | None = None
    volume: float | None = None
    amount: float | None = None
    bid1: float | None = None
    ask1: float | None = None
    quote_time: str = ""
    data_status: str = "NO_DATA"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MarketOverview:
    """One coherent market snapshot consumed by the GUI."""

    fetched_at: datetime
    bridge_healthy: bool
    quote_connected: bool
    indices: tuple[MarketQuote, ...] = ()
    watchlist: tuple[MarketQuote, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def status(self) -> str:
        if not self.bridge_healthy:
            return "BRIDGE_DOWN"
        if not self.quote_connected:
            return "QUOTE_DISCONNECTED"
        if self.errors:
            return "DEGRADED"
        return "READY"


@dataclass
class MarketEngine:
    """Fetch and normalise data from a compatible read-only market client."""

    client: Any
    now: Any = field(default=lambda: datetime.now(_SHANGHAI_TZ), repr=False)

    def refresh(self, symbols: Iterable[str]) -> MarketOverview:
        """Fetch service health, major indices and a watchlist snapshot.

        Individual endpoint failures are collected in ``errors`` so the GUI can
        still render any data that was returned successfully.
        """
        codes = normalise_symbols(symbols)
        errors: list[str] = []

        bridge_healthy = False
        try:
            health = self.client.health_check()
            bridge_healthy = isinstance(health, dict) and health.get("status") == "ok"
            if not bridge_healthy:
                errors.append("Bridge 健康检查未返回 ok")
        except Exception as exc:  # transport/runtime errors belong in the snapshot
            errors.append(f"Bridge 健康检查失败: {exc}")

        quote_connected = False
        try:
            connection = self.client.get_connection_status()
            quote_connected = bool(
                isinstance(connection, dict) and connection.get("connected", False)
            )
            if not quote_connected:
                detail = (
                    connection.get("error", "行情服务器未连接")
                    if isinstance(connection, dict)
                    else "行情服务器未连接"
                )
                errors.append(str(detail))
        except Exception as exc:
            errors.append(f"行情连接状态获取失败: {exc}")

        indices: tuple[MarketQuote, ...] = ()
        try:
            indices = tuple(self._parse_indices(self.client.get_major_indices()))
        except Exception as exc:
            errors.append(f"主要指数获取失败: {exc}")

        watchlist: tuple[MarketQuote, ...] = ()
        if codes:
            try:
                watchlist = self.get_quotes(codes)
            except Exception as exc:
                errors.append(f"自选行情获取失败: {exc}")

        return MarketOverview(
            fetched_at=self._now(),
            bridge_healthy=bridge_healthy,
            quote_connected=quote_connected,
            indices=indices,
            watchlist=watchlist,
            errors=tuple(dict.fromkeys(errors)),
        )

    def get_quotes(self, symbols: Iterable[str]) -> tuple[MarketQuote, ...]:
        """Return normalised quotes without fetching indices or service status.

        This is the efficient entry point for scanners: one batch snapshot is
        fetched, names are resolved best-effort, and input order is preserved.
        """
        codes = normalise_symbols(symbols)
        if not codes:
            return ()
        raw = self.client.get_market_snapshot(codes)
        tick_map = self._unwrap_tick_map(raw)
        names = self._get_names(codes)
        return tuple(
            self._quote_from_tick(
                symbol,
                self._find_tick(tick_map, symbol),
                fallback_name=names.get(symbol, ""),
            )
            for symbol in codes
        )

    def get_history(
        self,
        symbol: str,
        *,
        period: str = "1d",
        count: int = 120,
        dividend_type: str = "none",
    ):
        """Return historical K-line data for one normalised symbol."""
        codes = normalise_symbols([symbol])
        if not codes:
            raise ValueError("股票代码不能为空")
        return self.client.get_history_ex(
            codes,
            period=period,
            count=count,
            dividend_type=dividend_type,
        ).get(codes[0])

    def _now(self) -> datetime:
        value = self.now() if callable(self.now) else self.now
        if not isinstance(value, datetime):
            raise TypeError("now must be a datetime or a callable returning datetime")
        if value.tzinfo is None:
            value = value.replace(tzinfo=_SHANGHAI_TZ)
        return value.astimezone(_SHANGHAI_TZ)

    @staticmethod
    def _unwrap_tick_map(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            return {}
        nested = payload.get("data")
        if isinstance(nested, dict):
            return nested
        return payload

    @staticmethod
    def _find_tick(tick_map: dict[str, Any], symbol: str) -> dict[str, Any]:
        tick = tick_map.get(symbol) or tick_map.get(symbol.upper()) or {}
        return tick if isinstance(tick, dict) else {}

    def _get_names(self, codes: list[str]) -> dict[str, str]:
        """Best-effort name lookup; quote rendering must not depend on it."""
        method = getattr(self.client, "get_batch_stock_name", None)
        if method is None:
            return {}
        try:
            payload = method(codes)
        except Exception:
            return {}
        if not isinstance(payload, dict):
            return {}
        return {
            str(code).upper(): str(name)
            for code, name in payload.items()
            if name
        }

    def _parse_indices(self, payload: Any) -> list[MarketQuote]:
        if not isinstance(payload, dict):
            return []
        tick_map = self._unwrap_tick_map(payload)
        codes = payload.get("indices")
        if not isinstance(codes, list):
            codes = list(tick_map)
        return [
            self._quote_from_tick(
                str(code),
                self._find_tick(tick_map, str(code)),
                fallback_name=_INDEX_NAMES.get(str(code).upper(), ""),
            )
            for code in normalise_symbols(codes)
        ]

    @staticmethod
    def _quote_from_tick(
        symbol: str,
        tick: dict[str, Any],
        *,
        fallback_name: str = "",
    ) -> MarketQuote:
        last = _first_number(tick, "lastPrice", "last", "price")
        previous_close = _first_number(tick, "lastClose", "preClose", "previousClose")
        change = (
            last - previous_close
            if last is not None and previous_close is not None
            else None
        )
        change_pct = (
            change / previous_close * 100
            if change is not None and previous_close not in (None, 0)
            else None
        )
        name = str(
            tick.get("name")
            or tick.get("instrumentName")
            or fallback_name
            or ""
        )
        quote_time = (
            tick.get("time")
            or tick.get("timetag")
            or tick.get("datetime")
            or ""
        )
        return MarketQuote(
            symbol=symbol.upper(),
            name=name,
            last_price=last,
            previous_close=previous_close,
            change=round(change, 4) if change is not None else None,
            change_pct=round(change_pct, 2) if change_pct is not None else None,
            open_price=_first_number(tick, "open"),
            high_price=_first_number(tick, "high"),
            low_price=_first_number(tick, "low"),
            volume=_first_number(tick, "volume", "pvolume"),
            amount=_first_number(tick, "amount", "turnover"),
            bid1=_first_level(tick, "bidPrice", "bid1", "bidPrice1"),
            ask1=_first_level(tick, "askPrice", "ask1", "askPrice1"),
            quote_time=str(quote_time),
            data_status="OK" if tick and last is not None else "NO_DATA",
        )


__all__ = [
    "MarketEngine",
    "MarketOverview",
    "MarketQuote",
    "normalise_symbols",
]
