"""Fleet health metric (LAN-159). Pure functions, no I/O, no model calls.

- A device is **healthy** when it was inspected and has no P0–P2 risk row.
  P3 rows are hints and do not make a device unhealthy.
- ``healthy_rate`` = healthy devices / inspected devices, as a floored integer
  percent (0–100). ``None`` when nothing was inspected.
- ``device_score`` = 100 minus the device's own risk deductions, floored at 0.
  Used for the device dossier and for sorting; it is not summed across devices.

The same functions serve ``analysis.json`` (new days) and the cockpit (old days
that predate these fields are derived from their ``inspected`` and ``risks``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

UNHEALTHY_SEVERITIES = frozenset({"P0", "P1", "P2"})


def _deduction(row: Mapping[str, Any]) -> int:
    raw = row.get("deduction")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0
    return int(raw)


def device_score(risks: Iterable[Mapping[str, Any]]) -> int:
    """100 minus this device's deductions, clamped to [0, 100]."""
    score = 100 - sum(_deduction(row) for row in risks)
    return max(0, min(100, score))


def is_unhealthy(risks: Iterable[Mapping[str, Any]]) -> bool:
    return any(str(row.get("severity")) in UNHEALTHY_SEVERITIES for row in risks)


def healthy_rate(healthy: int, inspected: int) -> int | None:
    if inspected <= 0:
        return None
    return max(0, min(100, healthy * 100 // inspected))


def fleet_health(
    inspected_ids: Iterable[str], risks: Iterable[Mapping[str, Any]]
) -> tuple[int, int | None]:
    """Return ``(healthy_devices, healthy_rate)`` for one day."""
    ids = {str(d) for d in inspected_ids if str(d).strip()}
    unhealthy = {
        str(row.get("device_id"))
        for row in risks
        if str(row.get("severity")) in UNHEALTHY_SEVERITIES
    }
    healthy = len(ids - unhealthy)
    return healthy, healthy_rate(healthy, len(ids))


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def analysis_fleet_health(analysis: Mapping[str, Any]) -> tuple[int | None, int | None]:
    """``(healthy_devices, healthy_rate)`` from an analysis.json object.

    Prefers the stored fields; days written before LAN-159 are derived from
    ``inspected`` and ``risks``. ``(None, None)`` when no inspected list exists.
    """
    stored_n = _int_or_none(analysis.get("healthy_devices"))
    if stored_n is not None and "healthy_rate" in analysis:
        return stored_n, _int_or_none(analysis.get("healthy_rate"))
    inspected = analysis.get("inspected")
    if not isinstance(inspected, list) or not inspected:
        return None, None
    ids = [
        str(row.get("device_id") or "")
        for row in inspected
        if isinstance(row, Mapping)
    ]
    raw_risks = analysis.get("risks")
    risks = [r for r in raw_risks if isinstance(r, Mapping)] if isinstance(raw_risks, list) else []
    return fleet_health(ids, risks)
