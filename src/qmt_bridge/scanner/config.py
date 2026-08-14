"""Configuration model for the Ubuntu read-only market scanner."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from qmt_bridge.market_engine import normalise_symbols


DEFAULT_SYMBOLS = (
    "000001.SZ",  # 平安银行
    "600519.SH",  # 贵州茅台
    "000858.SZ",  # 五粮液
    "300750.SZ",  # 宁德时代
    "601318.SH",  # 中国平安
    "600036.SH",  # 招商银行
)


@dataclass(frozen=True)
class ScannerConfig:
    """One complete, serialisable scanner configuration."""

    symbols: tuple[str, ...] = DEFAULT_SYMBOLS
    interval_seconds: int = 60
    market_hours_only: bool = True
    database: str = "data/market_scanner.db"
    provider: str = "tencent"
    min_price: float = 2.0
    max_price: float = 2000.0
    min_change_pct: float = 1.0
    max_change_pct: float = 6.0
    min_amount: float = 100_000_000.0
    ma_period: int = 20
    require_above_ma: bool = True
    volume_period: int = 20
    min_volume_ratio: float = 1.5
    breakout_period: int = 20
    require_breakout: bool = True
    history_dividend_type: str = "front"
    max_technical_candidates: int = 100

    def __post_init__(self) -> None:
        if not self.symbols:
            raise ValueError("scanner symbols cannot be empty")
        if self.interval_seconds < 15:
            raise ValueError("interval_seconds must be at least 15")
        if self.min_price > self.max_price:
            raise ValueError("min_price cannot exceed max_price")
        if self.min_change_pct > self.max_change_pct:
            raise ValueError("min_change_pct cannot exceed max_change_pct")
        if min(self.ma_period, self.volume_period, self.breakout_period) < 2:
            raise ValueError("technical periods must be at least 2")
        if self.min_volume_ratio < 0:
            raise ValueError("min_volume_ratio cannot be negative")
        if self.max_technical_candidates < 1:
            raise ValueError("max_technical_candidates must be positive")
        if self.provider != "tencent":
            raise ValueError(f"unsupported scanner provider: {self.provider}")

    @property
    def history_count(self) -> int:
        return max(self.ma_period, self.volume_period, self.breakout_period) + 5

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["symbols"] = list(self.symbols)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ScannerConfig":
        filters = payload.get("filters", {})
        technical = payload.get("technical", {})
        symbols = tuple(normalise_symbols(payload.get("symbols", DEFAULT_SYMBOLS)))
        return cls(
            symbols=symbols,
            interval_seconds=int(payload.get("interval_seconds", 60)),
            market_hours_only=bool(payload.get("market_hours_only", True)),
            database=str(payload.get("database", "data/market_scanner.db")),
            provider=str(payload.get("provider", "tencent")),
            min_price=float(filters.get("min_price", 2.0)),
            max_price=float(filters.get("max_price", 2000.0)),
            min_change_pct=float(filters.get("min_change_pct", 1.0)),
            max_change_pct=float(filters.get("max_change_pct", 6.0)),
            min_amount=float(filters.get("min_amount", 100_000_000.0)),
            ma_period=int(technical.get("ma_period", 20)),
            require_above_ma=bool(technical.get("require_above_ma", True)),
            volume_period=int(technical.get("volume_period", 20)),
            min_volume_ratio=float(technical.get("min_volume_ratio", 1.5)),
            breakout_period=int(technical.get("breakout_period", 20)),
            require_breakout=bool(technical.get("require_breakout", True)),
            history_dividend_type=str(
                technical.get("history_dividend_type", "front")
            ),
            max_technical_candidates=int(payload.get("max_technical_candidates", 100)),
        )


def load_scanner_config(path: str | Path | None = None) -> ScannerConfig:
    """Load scanner JSON, or return safe defaults when no path is supplied."""
    if path is None:
        return ScannerConfig()
    config_path = Path(path)
    try:
        payload = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"scanner config not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid scanner JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("scanner config root must be an object")
    return ScannerConfig.from_dict(payload)
