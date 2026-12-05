"""Runtime analysis/registration thresholds (CPU/mem/temp).

Defaults match the previous risk_engine hard-coded constants.
``get_thresholds`` is the single read entry for report and registration.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from aion.config import ConfigError

# Previous risk_engine constants — also the no-settings defaults.
_DEFAULT_CPU_P3 = 80.0
_DEFAULT_CPU_P2 = 90.0
_DEFAULT_MEM_P3 = 80.0
_DEFAULT_MEM_P2 = 90.0
_DEFAULT_TEMP_C = 70.0

_KEYS = (
    "cpu_p3_percent",
    "cpu_p2_percent",
    "mem_p3_percent",
    "mem_p2_percent",
    "temp_abnormal_c",
)


@dataclass(frozen=True)
class Thresholds:
    cpu_p3_percent: float = _DEFAULT_CPU_P3
    cpu_p2_percent: float = _DEFAULT_CPU_P2
    mem_p3_percent: float = _DEFAULT_MEM_P3
    mem_p2_percent: float = _DEFAULT_MEM_P2
    temp_abnormal_c: float = _DEFAULT_TEMP_C

    def as_settings_map(self) -> dict[str, float]:
        return asdict(self)


DEFAULT_THRESHOLDS = Thresholds()


def _as_non_neg_float(raw: Any, name: str, source: Path | str) -> float:
    if isinstance(raw, bool) or raw is None:
        raise ConfigError(f"settings {name} must be a number, got {raw!r}: {source}")
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str) and raw.strip():
        try:
            value = float(raw.strip())
        except ValueError as exc:
            raise ConfigError(
                f"settings {name} must be a number, got {raw!r}: {source}"
            ) from exc
    else:
        raise ConfigError(f"settings {name} must be a number, got {raw!r}: {source}")
    # LAN-172: nan compares false to everything and inf never trips, so either would
    # silently switch the CPU / memory band off.
    if not math.isfinite(value):
        raise ConfigError(f"settings {name} must be a finite number, got {raw!r}: {source}")
    if value < 0:
        raise ConfigError(f"settings {name} must be >= 0, got {value}: {source}")
    return value


def get_thresholds(
    settings: dict[str, Any] | None = None,
    *,
    source: Path | str | None = None,
) -> Thresholds:
    """Return thresholds from a settings mapping; missing section uses defaults."""
    origin: Path | str = source if source is not None else "<settings>"
    if not settings:
        return DEFAULT_THRESHOLDS
    section = settings.get("thresholds")
    if section is None:
        return DEFAULT_THRESHOLDS
    if not isinstance(section, dict):
        raise ConfigError(f"settings thresholds must be a mapping: {origin}")
    values = DEFAULT_THRESHOLDS.as_settings_map()
    for key in _KEYS:
        if key not in section:
            continue
        values[key] = _as_non_neg_float(section[key], f"thresholds.{key}", origin)
    return Thresholds(**values)
