"""Deterministic quick and technical filters for market scanning."""

from __future__ import annotations

from typing import Any, Iterable

from qmt_bridge.market_engine import MarketQuote

from .config import ScannerConfig
from .models import TechnicalSnapshot


def passes_quick_filters(quote: MarketQuote, config: ScannerConfig) -> bool:
    """Apply inexpensive snapshot filters before any K-line request."""
    return bool(
        quote.data_status == "OK"
        and quote.last_price is not None
        and config.min_price <= quote.last_price <= config.max_price
        and quote.change_pct is not None
        and config.min_change_pct <= quote.change_pct <= config.max_change_pct
        and quote.amount is not None
        and quote.amount >= config.min_amount
        and "ST" not in quote.name.upper()
    )


def evaluate_technical_filters(
    quote: MarketQuote,
    rows: Iterable[dict[str, Any]],
    config: ScannerConfig,
) -> TechnicalSnapshot:
    """Calculate MA, volume ratio and breakout against prior daily bars."""
    records = [row for row in rows if isinstance(row, dict)]
    required = max(config.ma_period - 1, config.volume_period, config.breakout_period)
    if len(records) < required:
        raise ValueError(
            f"{quote.symbol} K线不足: 需要至少 {required} 条，实际 {len(records)} 条"
        )
    if quote.last_price is None or quote.volume is None:
        raise ValueError(f"{quote.symbol} 缺少最新价或成交量")

    quote_day = quote.quote_time[:10].replace("-", "")
    last_bar_day = str(records[-1].get("time", ""))[:10].replace("-", "")
    prior_records = records[:-1] if quote_day and quote_day == last_bar_day else records
    if len(prior_records) < required:
        raise ValueError(
            f"{quote.symbol} 历史K线不足: 需要 {required} 条已完成K线，实际 {len(prior_records)} 条"
        )

    previous_closes = _numbers(row.get("close") for row in prior_records)
    previous_volumes = _numbers(row.get("volume") for row in prior_records)
    previous_highs = _numbers(row.get("high") for row in prior_records)
    if len(previous_closes) < config.ma_period - 1:
        raise ValueError(f"{quote.symbol} 收盘价数据不足")
    if len(previous_volumes) < config.volume_period:
        raise ValueError(f"{quote.symbol} 成交量数据不足")
    if len(previous_highs) < config.breakout_period:
        raise ValueError(f"{quote.symbol} 最高价数据不足")

    ma_source = previous_closes[-(config.ma_period - 1) :] + [quote.last_price]
    ma_value = sum(ma_source) / len(ma_source)
    average_volume = (
        sum(previous_volumes[-config.volume_period :]) / config.volume_period
    )
    volume_ratio = quote.volume / average_volume if average_volume > 0 else 0.0
    breakout_level = max(previous_highs[-config.breakout_period :])
    above_ma = quote.last_price > ma_value
    breakout = quote.last_price > breakout_level

    matched = (
        (not config.require_above_ma or above_ma)
        and volume_ratio >= config.min_volume_ratio
        and (not config.require_breakout or breakout)
    )
    reasons = [
        f"涨幅 {quote.change_pct:+.2f}%",
        f"成交额 {quote.amount / 100_000_000:.2f} 亿元",
    ]
    if above_ma:
        reasons.append(f"价格站上 MA{config.ma_period}")
    reasons.append(f"量比 {volume_ratio:.2f}x")
    if breakout:
        reasons.append(f"突破 {config.breakout_period} 日高点")

    return TechnicalSnapshot(
        ma_value=round(ma_value, 4),
        volume_ratio=round(volume_ratio, 4),
        breakout_level=round(breakout_level, 4),
        above_ma=above_ma,
        breakout=breakout,
        matched=matched,
        reasons=tuple(reasons),
    )


def _numbers(values: Iterable[Any]) -> list[float]:
    result: list[float] = []
    for value in values:
        try:
            result.append(float(value))
        except (TypeError, ValueError):
            continue
    return result


__all__ = ["evaluate_technical_filters", "passes_quick_filters"]
