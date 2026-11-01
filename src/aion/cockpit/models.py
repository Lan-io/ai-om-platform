"""Cockpit read-model types. No collect, no risk_engine, no HTTP."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

DisplayStatus = Literal[
    "healthy",
    "info",
    "warning",
    "critical",
    "collect_failed",
    "not_run",
    "no_data",
    "parse_warning",
]

DISPLAY_STATUSES: tuple[DisplayStatus, ...] = (
    "healthy",
    "info",
    "warning",
    "critical",
    "collect_failed",
    "not_run",
    "no_data",
    "parse_warning",
)

# Worst-first rollup for a day. not_run is worse than healthy but not a risk.
_STATUS_RANK: dict[str, int] = {
    "no_data": 0,
    "critical": 1,
    "collect_failed": 2,
    "warning": 3,
    "parse_warning": 4,
    "info": 5,
    "not_run": 6,
    "healthy": 7,
}


def status_rank(status: str) -> int:
    return _STATUS_RANK.get(status, 99)


def worst_status(values: list[str]) -> DisplayStatus:
    if not values:
        return "no_data"
    best = min(values, key=status_rank)
    if best in DISPLAY_STATUSES:
        return best  # type: ignore[return-value]
    return "no_data"


def _omit_none(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if value is not None}


@dataclass(frozen=True)
class RiskEvent:
    """One analysis.json risk row, mapped so callers need not know source keys."""

    device_id: str
    severity: str | None
    code: str | None
    problem: str | None
    impact: str | None = None
    recommendation: str | None = None
    hostname: str | None = None
    management_ip: str | None = None
    vendor: str | None = None
    role: str | None = None
    port: str | None = None
    trend_status: str | None = None
    trend_status_label: str | None = None
    consecutive_days: int | None = None
    clock_unreliable: bool | None = None
    device_recorded_time: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return _omit_none(
            {
                "device_id": self.device_id,
                "severity": self.severity,
                "code": self.code,
                "problem": self.problem,
                "impact": self.impact,
                "recommendation": self.recommendation,
                "hostname": self.hostname,
                "management_ip": self.management_ip,
                "vendor": self.vendor,
                "role": self.role,
                "port": self.port,
                "trend_status": self.trend_status,
                "trend_status_label": self.trend_status_label,
                "consecutive_days": self.consecutive_days,
                "clock_unreliable": self.clock_unreliable,
                "device_recorded_time": self.device_recorded_time,
            }
        )


@dataclass(frozen=True)
class DeviceDay:
    device_id: str
    date: str
    status: DisplayStatus
    parse_warning: bool
    hostname: str | None = None
    management_ip: str | None = None
    vendor: str | None = None
    role: str | None = None
    site: str | None = None
    enabled: bool | None = None
    basic_status: str | None = None
    standard_status: str | None = None
    risk_level: str | None = None
    device_score: int | None = None
    risks: list[RiskEvent] = field(default_factory=list)
    parse_warnings: list[dict[str, Any]] = field(default_factory=list)
    backup_status: str | None = None
    backup_status_label: str | None = None
    backup_change_summary: str | None = None
    backup_previous_date: str | None = None
    cpu_percent: float | None = None
    memory_percent: float | None = None
    cpu_delta: float | None = None
    memory_delta: float | None = None
    clock_unreliable: bool | None = None
    device_recorded_time: str | None = None
    clock_note: str | None = None
    ntp_status: str | None = None
    clock_status: str | None = None
    ntp_synchronized: bool | None = None

    def to_dict(self, *, compact: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "device_id": self.device_id,
            "date": self.date,
            "status": self.status,
            "parse_warning": self.parse_warning,
        }
        optional = _omit_none(
            {
                "hostname": self.hostname,
                "management_ip": self.management_ip,
                "vendor": self.vendor,
                "role": self.role,
                "site": self.site,
                "enabled": self.enabled,
                "basic_status": self.basic_status,
                "standard_status": self.standard_status,
                "risk_level": self.risk_level,
                "device_score": self.device_score,
                "backup_status": self.backup_status,
                "backup_status_label": self.backup_status_label,
                "backup_change_summary": self.backup_change_summary,
                "backup_previous_date": self.backup_previous_date,
                "cpu_percent": self.cpu_percent,
                "memory_percent": self.memory_percent,
                "cpu_delta": self.cpu_delta,
                "memory_delta": self.memory_delta,
                "clock_unreliable": self.clock_unreliable,
                "device_recorded_time": self.device_recorded_time,
                "clock_note": self.clock_note,
                "ntp_status": self.ntp_status,
                "clock_status": self.clock_status,
                "ntp_synchronized": self.ntp_synchronized,
            }
        )
        payload.update(optional)
        if not compact:
            payload["risks"] = [item.to_dict() for item in self.risks]
            payload["parse_warnings"] = list(self.parse_warnings)
        return payload

    def to_cell(self) -> dict[str, Any]:
        cell: dict[str, Any] = {
            "date": self.date,
            "status": self.status,
            "parse_warning": self.parse_warning,
        }
        if self.risk_level is not None:
            cell["risk_level"] = self.risk_level
        if self.device_score is not None:
            cell["device_score"] = self.device_score
        return cell


@dataclass(frozen=True)
class DaySummary:
    date: str
    day_status: DisplayStatus
    data_present: bool
    reports_present: bool
    has_analysis: bool
    has_daily_inspection_html: bool
    has_registration_xlsx: bool
    inventory_total: int
    attempted: int | None
    inspected: int | None
    failed: int | None
    not_run: int | None
    high_risk: int | None
    info: int | None
    risk_total: int | None
    status_counts: dict[str, int]
    devices: list[DeviceDay]
    healthy_devices: int | None = None
    healthy_rate: int | None = None
    analysis_risk_level: str | None = None

    def to_dict(self, *, include_devices: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "date": self.date,
            "day_status": self.day_status,
            "data_present": self.data_present,
            "reports_present": self.reports_present,
            "has_analysis": self.has_analysis,
            "exports": {
                "daily_inspection_html": self.has_daily_inspection_html,
                "registration_xlsx": self.has_registration_xlsx,
            },
            "counts": {
                "inventory_total": self.inventory_total,
                "attempted": self.attempted,
                "inspected": self.inspected,
                "failed": self.failed,
                "not_run": self.not_run,
                "high_risk": self.high_risk,
                "info": self.info,
                "risk_total": self.risk_total,
            },
            "status_counts": dict(self.status_counts),
        }
        extra = _omit_none(
            {
                "healthy_devices": self.healthy_devices,
                "healthy_rate": self.healthy_rate,
                "analysis_risk_level": self.analysis_risk_level,
            }
        )
        payload.update(extra)
        if include_devices:
            payload["devices"] = [item.to_dict() for item in self.devices]
        return payload
