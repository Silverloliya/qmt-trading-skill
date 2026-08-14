"""Data models emitted by the market scanner."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class TechnicalSnapshot:
    ma_value: float
    volume_ratio: float
    breakout_level: float
    above_ma: bool
    breakout: bool
    matched: bool
    reasons: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ScannerMatch:
    scan_id: str
    detected_at: str
    symbol: str
    name: str
    last_price: float
    change_pct: float
    amount: float
    ma_value: float
    volume_ratio: float
    breakout_level: float
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ScanRun:
    scan_id: str
    started_at: str
    finished_at: str
    status: str
    provider: str
    universe_size: int
    quick_candidates: int
    matched_count: int
    matches: tuple[ScannerMatch, ...] = ()
    errors: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
