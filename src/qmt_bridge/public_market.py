"""Cross-platform, read-only market client for the first Ubuntu milestone.

The client intentionally implements the small subset of ``QMTClient`` used by
``MarketEngine``.  It lets the dashboard run on Linux before an official
Linux xtquant package/token is available.  The transport uses Tencent's public
web quote and K-line endpoints and has no third-party Python dependencies.

This provider is intended for development and visual verification.  It is not
an execution price source and must never be used to place orders.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar, Iterable
from urllib.parse import urlencode
from urllib.request import Request, urlopen


_SYMBOL_RE = re.compile(r"^(?P<code>\d{6})\.(?P<market>SH|SZ|BJ)$")
_QUOTE_RE = re.compile(r'v_(?P<source>[a-z]+\d+)="(?P<body>.*?)";', re.DOTALL)


class PublicMarketError(RuntimeError):
    """Raised when the public read-only market provider is unavailable."""


def _normalise_symbols(symbols: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in symbols:
        symbol = str(value).strip().upper()
        if symbol and symbol not in seen:
            seen.add(symbol)
            result.append(symbol)
    return result


def _number(value: Any) -> float | None:
    if value in (None, "", "--"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _field(fields: list[str], index: int) -> str:
    return fields[index] if index < len(fields) else ""


def _format_quote_time(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return value or ""


@dataclass
class TencentMarketClient:
    """QMTClient-compatible subset backed by Tencent's public market pages."""

    timeout: float = 8.0
    cache_ttl: float = 1.0
    base_url: str = field(default="tencent://public-market", init=False)
    provider_name: str = field(default="腾讯公开行情", init=False)
    _quote_cache: dict[tuple[str, ...], tuple[float, dict[str, dict[str, Any]]]] = field(
        default_factory=dict,
        init=False,
        repr=False,
    )

    supported_periods: ClassVar[tuple[str, ...]] = (
        "1d",
        "1m",
        "5m",
        "15m",
        "30m",
        "60m",
    )
    major_indices: ClassVar[tuple[str, ...]] = (
        "000001.SH",
        "399001.SZ",
        "399006.SZ",
        "000300.SH",
        "000016.SH",
        "000905.SH",
        "000852.SH",
    )

    _quote_endpoint: ClassVar[str] = "https://qt.gtimg.cn/q="
    _fq_kline_endpoint: ClassVar[str] = (
        "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    )
    _minute_kline_endpoint: ClassVar[str] = (
        "https://ifzq.gtimg.cn/appstock/app/kline/mkline"
    )

    def health_check(self) -> dict[str, Any]:
        """Report the local adapter status without making an extra request."""
        return {
            "status": "ok",
            "service": "local-public-market",
            "provider": self.provider_name,
            "read_only": True,
        }

    def get_connection_status(self) -> dict[str, Any]:
        """Probe one index so MarketEngine can surface internet/API failures."""
        try:
            quote = self._get_quotes([self.major_indices[0]]).get(self.major_indices[0], {})
            connected = quote.get("lastPrice") is not None
            result: dict[str, Any] = {
                "connected": connected,
                "provider": self.provider_name,
            }
            if not connected:
                result["error"] = "公开行情接口未返回有效价格"
            return result
        except Exception as exc:
            return {
                "connected": False,
                "provider": self.provider_name,
                "error": str(exc),
            }

    def get_major_indices(self) -> dict[str, Any]:
        codes = list(self.major_indices)
        return {"indices": codes, "data": self._get_quotes(codes)}

    def get_market_snapshot(self, symbols: Iterable[str]) -> dict[str, dict[str, Any]]:
        return self._get_quotes(_normalise_symbols(symbols))

    def get_batch_stock_name(self, symbols: Iterable[str]) -> dict[str, str]:
        quotes = self._get_quotes(_normalise_symbols(symbols))
        return {
            symbol: str(quote.get("name", ""))
            for symbol, quote in quotes.items()
            if quote.get("name")
        }

    def get_history_ex(
        self,
        stocks: Iterable[str],
        period: str = "1d",
        start_time: str = "",
        end_time: str = "",
        count: int = -1,
        dividend_type: str = "none",
        fill_data: bool = True,
    ) -> dict[str, list[dict[str, Any]]]:
        """Return OHLCV records using the shape expected by MarketEngine."""
        del start_time, end_time, fill_data  # unsupported by this lightweight provider
        limit = max(1, min(int(count) if int(count) > 0 else 120, 640))
        return {
            symbol: self._get_history(symbol, period, limit, dividend_type)
            for symbol in _normalise_symbols(stocks)
        }

    def get_server_version(self) -> str:
        return "Ubuntu 本机模式"

    def get_xtdata_version(self) -> str:
        return "未使用 xtquant"

    def _get_quotes(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        key = tuple(symbols)
        cached = self._quote_cache.get(key)
        now = time.monotonic()
        if cached and now - cached[0] <= self.cache_ttl:
            return cached[1]

        source_to_symbol: dict[str, str] = {}
        result: dict[str, dict[str, Any]] = {symbol: {} for symbol in symbols}
        for symbol in symbols:
            source = self._source_symbol(symbol)
            if source:
                source_to_symbol[source] = symbol

        if not source_to_symbol:
            return result

        url = self._quote_endpoint + ",".join(source_to_symbol)
        payload = self._request(url).decode("gbk", errors="replace")
        for match in _QUOTE_RE.finditer(payload):
            symbol = source_to_symbol.get(match.group("source"))
            if symbol:
                result[symbol] = self._parse_quote_fields(
                    symbol,
                    match.group("body").split("~"),
                )

        self._quote_cache[key] = (now, result)
        return result

    def _get_history(
        self,
        symbol: str,
        period: str,
        count: int,
        dividend_type: str,
    ) -> list[dict[str, Any]]:
        source = self._source_symbol(symbol)
        if not source:
            return []

        minute_periods = {
            "1m": "m1",
            "5m": "m5",
            "15m": "m15",
            "30m": "m30",
            "60m": "m60",
            "1h": "m60",
        }
        if period in minute_periods:
            data_key = minute_periods[period]
            param = f"{source},{data_key},,{count}"
            endpoint = self._minute_kline_endpoint
        else:
            period_map = {"1d": "day", "1w": "week", "1mon": "month"}
            if period not in period_map:
                raise ValueError(f"腾讯公开行情暂不支持 K 线周期: {period}")
            base_key = period_map[period]
            adjust = {
                "front": "qfq",
                "front_ratio": "qfq",
                "back": "hfq",
                "back_ratio": "hfq",
            }.get(dividend_type, "")
            data_key = f"{adjust}{base_key}" if adjust else base_key
            param = f"{source},{base_key},,,{count}"
            if adjust:
                param += f",{adjust}"
            endpoint = self._fq_kline_endpoint

        url = f"{endpoint}?{urlencode({'param': param})}"
        try:
            payload = json.loads(self._request(url).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PublicMarketError(f"K 线响应解析失败: {exc}") from exc
        if payload.get("code") != 0:
            raise PublicMarketError(payload.get("msg") or "K 线接口返回错误")

        source_data = payload.get("data", {}).get(source, {})
        rows = source_data.get(data_key, [])
        return [self._parse_kline_row(row) for row in rows if len(row) >= 6]

    def _request(self, url: str) -> bytes:
        request = Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (QMT-Bridge Ubuntu Market Dashboard)",
                "Referer": "https://gu.qq.com/",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except Exception as exc:
            raise PublicMarketError(f"{self.provider_name}请求失败: {exc}") from exc

    @staticmethod
    def _source_symbol(symbol: str) -> str:
        match = _SYMBOL_RE.fullmatch(symbol)
        if not match:
            return ""
        return f"{match.group('market').lower()}{match.group('code')}"

    @staticmethod
    def _parse_quote_fields(symbol: str, fields: list[str]) -> dict[str, Any]:
        composite = _field(fields, 35).split("/")
        volume = _number(composite[1]) if len(composite) > 1 else _number(_field(fields, 6))
        amount = _number(composite[2]) if len(composite) > 2 else None
        return {
            "symbol": symbol,
            "name": _field(fields, 1),
            "lastPrice": _number(_field(fields, 3)),
            "lastClose": _number(_field(fields, 4)),
            "open": _number(_field(fields, 5)),
            "high": _number(_field(fields, 33)),
            "low": _number(_field(fields, 34)),
            "volume": volume,
            "amount": amount,
            "bidPrice": [_number(_field(fields, 9))],
            "askPrice": [_number(_field(fields, 19))],
            "time": _format_quote_time(_field(fields, 30)),
        }

    @staticmethod
    def _parse_kline_row(row: list[Any]) -> dict[str, Any]:
        return {
            "time": row[0],
            "open": _number(row[1]),
            "close": _number(row[2]),
            "high": _number(row[3]),
            "low": _number(row[4]),
            "volume": _number(row[5]),
        }


__all__ = ["PublicMarketError", "TencentMarketClient"]
