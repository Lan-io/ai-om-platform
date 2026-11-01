"""Rule-based risk grading for a loaded inspection day.

Findings are **not merged across kinds**: one device may emit several risk rows
(one per distinct problem / alarm kind). Easier to sort, count, and explain.

Severity (per finding):

- P0  summary status=fail AND (role==core OR tags contains critical)
- P1  other status=fail;
      Critical/ERROR hardware (chassis fail, power fault, optical invalid);
      environment power/fan state Fault/Fail/Abnormal/Error (Absent
      excluded; power deduped against alarm_power_fault);
      core/critical backup missing when neither JSON collected nor dated .cfg
- P2  Major (port Down, optical removed);
      CPU>=cpu_p2_percent (default 90) or memory>=mem_p2_percent (default 90);
      temperature.abnormal>0
- P3  Warning/INFO alarms (half-duplex, power-absent INFO);
      CPU>=cpu_p3_percent (default 80) or memory>=mem_p3_percent (default 80);
      ntp_synchronized is false;
      non-critical backup missing

Fleet health (LAN-159, ``aion.health``): ``healthy_devices`` counts
inspected devices with no P0–P2 row; ``healthy_rate`` is that count over
``inspected_count`` as a floored percent. Each inspected row carries
``device_score`` = 100 − that device's ``deduction`` sum (floor 0). Deductions
are never summed across devices.

risk_level is the worst finding:
  any P0 → CRITICAL; else any P1 → HIGH; else any P2 → MEDIUM; else LOW.

Alarm 影响/建议 come from alarm_text templates (kind + entity), not a
generic “未清除告警” line. This module never calls a model.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from aion.analysis.alarm_text import (
    brief_problem,
    collapse_port_repeats,
    filter_planned_findings,
    group_findings,
    parse_alarm_samples,
)
from aion.analysis.backup_continuity import (
    STATUS_CHANGED,
    STATUS_UNCHANGED,
    status_label,
)
from aion.analysis.day_trends import apply_day_trends
from aion.analysis.risk_age import apply_risk_age
from aion.analysis.load_day import DaySnapshot, DeviceRecord, PROFILES
from aion.health import device_score, fleet_health
from aion.thresholds import Thresholds, get_thresholds

# Runtime thresholds come from get_thresholds(settings) / analyze_day(thresholds=).
TOP_N = 10
_SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

DEDUCTION_COLLECT_CORE = 20
DEDUCTION_COLLECT_OTHER = 8
DEDUCTION_BACKUP_CRITICAL = 6
DEDUCTION_BACKUP_OTHER = 2
DEDUCTION_CPU_P2 = 5
DEDUCTION_CPU_P3 = 2
DEDUCTION_MEM_P2 = 5
DEDUCTION_MEM_P3 = 2
DEDUCTION_TEMP = 5
DEDUCTION_NTP = 2
DEDUCTION_ENV_HW_FAULT = 8


def is_core_or_critical(record: DeviceRecord) -> bool:
    if (record.role or "").strip().lower() == "core":
        return True
    return any(str(tag).strip().lower() == "critical" for tag in record.tags)


def _identity(record: DeviceRecord) -> dict[str, Any]:
    return {
        "device_id": record.device_id,
        "hostname": record.hostname,
        "management_ip": record.management_ip,
        "vendor": record.vendor,
        "role": record.role,
    }


def _risk(
    record: DeviceRecord,
    *,
    severity: str,
    code: str,
    problem: str,
    impact: str,
    recommendation: str,
    deduction: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row = _identity(record)
    row.update(
        {
            "severity": severity,
            "code": code,
            "problem": problem,
            "impact": impact,
            "recommendation": recommendation,
            "deduction": int(deduction),
        }
    )
    if extra:
        row.update(extra)
    return row


def _fail_profiles(record: DeviceRecord) -> list[str]:
    return [name for name in PROFILES if record.statuses.get(name) == "fail"]


def _port_repeats(items: list[Any]) -> list[dict[str, Any]]:
    """Per-port event counts in first-seen order. Not a score input."""
    out: list[dict[str, Any]] = []
    for item in items:
        name = str(getattr(item, "entity", "") or "").strip()
        if not name:
            continue
        raw = getattr(item, "repeat_count", 1)
        if isinstance(raw, bool):
            count = 1
        else:
            try:
                count = int(raw)
            except (TypeError, ValueError):
                count = 1
        if count < 1:
            count = 1
        out.append({"port": name, "repeat_count": count})
    return out


def _heaviest_alarm(items: list[Any]) -> Any:
    """Same-kind group representative: worst severity, then highest deduction.

    INFO-then-ERROR must follow the ERROR row, not the first item.
    """
    return min(
        items,
        key=lambda item: (
            _SEV_ORDER.get(str(getattr(item, "severity", "")), 9),
            -int(getattr(item, "deduction", 0) or 0),
        ),
    )


def _alarm_risks(record: DeviceRecord) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (grouped risk rows, per-line rows for 网络健康)."""
    alarm_findings = parse_alarm_samples(record.alarm_samples)
    # Recent logs: only typed events (DOWN / optical / power / chassis), not SNMP/SSH noise.
    log_findings = [
        item
        for item in parse_alarm_samples(record.recent_logs)
        if item.kind != "other"
    ]
    findings = collapse_port_repeats(
        filter_planned_findings(
            alarm_findings + log_findings,
            record.role,
        )
    )
    lines: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    for kind, items in group_findings(findings):
        head = _heaviest_alarm(items)
        problem = brief_problem(items)
        ports: list[str] = []
        seen_ports: set[str] = set()
        for item in items:
            name = (item.entity or "").strip()
            if not name or name in seen_ports:
                continue
            seen_ports.add(name)
            ports.append(name)
        extra = {
            "alarm_kind": kind,
            "native_level": head.native_level,
            "sample": head.snippet or head.raw,
            "sample_full": head.raw,
            "sample_count": sum(max(1, int(i.repeat_count or 1)) for i in items),
            "repeat_count": max((int(i.repeat_count or 1) for i in items), default=1),
            "port": ports[0] if ports else None,
            "ports": ports,
        }
        if kind == "port_down":
            repeats = _port_repeats(items)
            if repeats:
                extra["port_repeats"] = repeats
        risks.append(
            _risk(
                record,
                severity=head.severity,
                code=f"alarm_{kind}",
                problem=problem,
                impact=head.impact,
                recommendation=head.recommendation,
                deduction=head.deduction,
                extra=extra,
            )
        )
        for item in items:
            line = _identity(record)
            line.update(
                {
                    "severity": item.severity,
                    "code": f"alarm_{item.kind}",
                    "alarm_kind": item.kind,
                    "native_level": item.native_level,
                    "problem": item.snippet or item.title,
                    "sample": item.raw or item.snippet,
                    "sample_full": item.raw,
                    "repeat_count": int(item.repeat_count or 1),
                    "deduction": item.deduction,
                    "impact": item.impact,
                    "recommendation": item.recommendation,
                }
            )
            lines.append(line)
    return risks, lines


def collect_risks(
    record: DeviceRecord,
    *,
    thresholds: Thresholds | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Emit zero or more risk rows, plus flattened alarm lines."""
    t = thresholds if thresholds is not None else get_thresholds(None)
    risks: list[dict[str, Any]] = []
    failed = _fail_profiles(record)
    if failed:
        parts = []
        for name in failed:
            msg = record.fail_messages.get(name) or "采集失败"
            parts.append(f"{name}：{msg}")
        problem = "采集失败（" + "；".join(parts) + "）"
        if is_core_or_critical(record):
            risks.append(
                _risk(
                    record,
                    severity="P0",
                    code="collect_fail",
                    problem=problem,
                    impact="核心或关键设备当日未完成巡检，状态不可见，可能掩盖故障。",
                    recommendation="立即核对设备可达性、只读账号与当日采集日志，优先恢复该设备巡检。",
                    deduction=DEDUCTION_COLLECT_CORE,
                )
            )
        else:
            risks.append(
                _risk(
                    record,
                    severity="P1",
                    code="collect_fail",
                    problem=problem,
                    impact="该设备当日巡检未成功，相关指标缺失。",
                    recommendation="尽快复核会话与命令结果，确认是否为临时不可达或命令异常。",
                    deduction=DEDUCTION_COLLECT_OTHER,
                )
            )

    alarm_risks, alarm_lines = _alarm_risks(record)
    risks.extend(alarm_risks)

    alarm_codes = {r.get("code") for r in alarm_risks}
    if record.env_power_faults and "alarm_power_fault" not in alarm_codes:
        risks.append(
            _risk(
                record,
                severity="P1",
                code="env_power_fault",
                problem=(
                    "电源模块故障（环境表）："
                    + "、".join(record.env_power_faults)
                ),
                impact="电源冗余下降或单电源运行，再有故障可能导致设备掉电。",
                recommendation="现场核查对应电源模块与供电线路，必要时更换。",
                deduction=DEDUCTION_ENV_HW_FAULT,
            )
        )
    if record.env_fan_faults:
        risks.append(
            _risk(
                record,
                severity="P1",
                code="env_fan_fault",
                problem=(
                    "风扇故障（环境表）：" + "、".join(record.env_fan_faults)
                ),
                impact="散热能力下降，可能导致温度升高、降频或硬件损坏。",
                recommendation="现场检查风扇模块与进出风口，必要时更换风扇。",
                deduction=DEDUCTION_ENV_HW_FAULT,
            )
        )

    if record.backup_applicable and not record.backup_present:
        if is_core_or_critical(record):
            risks.append(
                _risk(
                    record,
                    severity="P1",
                    code="backup_missing",
                    problem="关键设备配置备份未采集，且当日 backups 下无对应 .cfg",
                    impact="故障回退缺少当日配置底稿。",
                    recommendation="当日对核心/关键设备补采 running-config 并确认 backups 落盘。",
                    deduction=DEDUCTION_BACKUP_CRITICAL,
                )
            )
        else:
            risks.append(
                _risk(
                    record,
                    severity="P3",
                    code="backup_missing",
                    problem="配置备份未采集，且当日 backups 下无对应 .cfg",
                    impact="非关键设备缺少当日配置副本。",
                    recommendation="在下次巡检前补做配置备份。",
                    deduction=DEDUCTION_BACKUP_OTHER,
                )
            )

    cpu = record.cpu_percent
    if cpu is not None:
        if cpu >= t.cpu_p2_percent:
            risks.append(
                _risk(
                    record,
                    severity="P2",
                    code="cpu_critical",
                    problem=f"CPU 使用率 {cpu:g}%（≥{t.cpu_p2_percent:g}%）",
                    impact="控制面或转发面可能已接近过载。",
                    recommendation="核查异常流量、环路或进程，必要时限流或扩容。",
                    deduction=DEDUCTION_CPU_P2,
                )
            )
        elif cpu >= t.cpu_p3_percent:
            risks.append(
                _risk(
                    record,
                    severity="P3",
                    code="cpu_high",
                    problem=f"CPU 使用率 {cpu:g}%（≥{t.cpu_p3_percent:g}%）",
                    impact="资源偏高，尚未到紧急阈值。",
                    recommendation="纳入观察，对比历史是否持续走高。",
                    deduction=DEDUCTION_CPU_P3,
                )
            )

    mem = record.memory_percent
    if mem is not None:
        if mem >= t.mem_p2_percent:
            risks.append(
                _risk(
                    record,
                    severity="P2",
                    code="mem_critical",
                    problem=f"内存使用率 {mem:g}%（≥{t.mem_p2_percent:g}%）",
                    impact="内存紧张可能导致协议或业务中断。",
                    recommendation="核查内存泄漏或表项膨胀，预留处理窗口。",
                    deduction=DEDUCTION_MEM_P2,
                )
            )
        elif mem >= t.mem_p3_percent:
            risks.append(
                _risk(
                    record,
                    severity="P3",
                    code="mem_high",
                    problem=f"内存使用率 {mem:g}%（≥{t.mem_p3_percent:g}%）",
                    impact="内存偏高，建议持续观察。",
                    recommendation="纳入观察，对比历史是否持续走高。",
                    deduction=DEDUCTION_MEM_P3,
                )
            )

    if record.temperature_abnormal is not None and record.temperature_abnormal > 0:
        max_c = (
            f"，最高 {record.temperature_max_c:g}°C"
            if record.temperature_max_c is not None
            else ""
        )
        risks.append(
            _risk(
                record,
                severity="P2",
                code="temperature_abnormal",
                problem=f"温度异常 {record.temperature_abnormal} 项{max_c}",
                impact="过热可能触发降频、告警或硬件损坏。",
                recommendation="检查机房空调、进风与设备风扇状态。",
                deduction=DEDUCTION_TEMP,
            )
        )

    if record.ntp_synchronized is False:
        detail = record.ntp_detail or "ntp_synchronized=false"
        risks.append(
            _risk(
                record,
                severity="P3",
                code="ntp_unsync",
                problem=f"NTP 未同步（{detail}）",
                impact="日志与告警时间不准，排障无法与其它设备对齐。",
                recommendation="核对 NTP 源地址、可达性与授时策略，确认 stratum 是否长期为 16。",
                deduction=DEDUCTION_NTP,
            )
        )

    return risks, alarm_lines


def _profile_block(snapshot: DaySnapshot, profile: str) -> dict[str, Any]:
    batch = snapshot.profiles[profile]
    # Incomplete still has counts (from meta). Missing entirely stays all zeros.
    use_counts = batch.present or batch.incomplete
    return {
        "eligible": batch.eligible if use_counts else 0,
        "succeeded": batch.succeeded if use_counts else 0,
        "failed": batch.failed if use_counts else 0,
        "skipped": batch.skipped if use_counts else 0,
        "started_at": batch.started_at,
        "finished_at": batch.finished_at,
        "present": batch.present,
        "incomplete": batch.incomplete,
        "source": batch.source or None,
    }


def _top_metric(
    devices: list[DeviceRecord], attr: str
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rec in devices:
        value = getattr(rec, attr)
        if value is None:
            continue
        item = _identity(rec)
        item["value"] = value
        rows.append(item)
    rows.sort(key=lambda row: (-float(row["value"]), row["hostname"]))
    return rows[:TOP_N]


def _recommendations(risks: list[dict[str, Any]]) -> list[str]:
    """One suggestion per risk, always naming 主机名 and 管理地址."""
    ordered: list[str] = []
    seen: set[str] = set()
    for risk in risks:
        rec = str(risk.get("recommendation") or "").strip()
        if not rec:
            continue
        host = str(risk.get("hostname") or risk.get("device_id") or "未知设备").strip()
        ip = str(risk.get("management_ip") or "—").strip() or "—"
        text = f"{host}（{ip}）：{rec}"
        if text in seen:
            continue
        seen.add(text)
        ordered.append(text)
    if not risks:
        ordered.append("当日无升级风险，维持现有巡检节奏即可。")
    return ordered


def _risk_level(risks: list[dict[str, Any]]) -> str:
    sevs = {str(r.get("severity")) for r in risks}
    if "P0" in sevs:
        return "CRITICAL"
    if "P1" in sevs:
        return "HIGH"
    if "P2" in sevs:
        return "MEDIUM"
    return "LOW"


def _was_inspected(record: DeviceRecord) -> bool:
    return bool(record.attempted or record.has_data_dir)


def _status_label(record: DeviceRecord, profile: str) -> str:
    raw = record.statuses.get(profile)
    if raw in ("ok", "fail", "skipped"):
        return raw
    if record.has_data_dir:
        return "data"
    return "—"


def _roster_row(record: DeviceRecord, device_risks: list[dict[str, Any]]) -> dict[str, Any]:
    worst = None
    if device_risks:
        worst = min(
            device_risks,
            key=lambda r: _SEV_ORDER.get(str(r.get("severity")), 9),
        )
    return {
        **_identity(record),
        "basic_status": _status_label(record, "basic"),
        "standard_status": _status_label(record, "standard"),
        "basic_status_source": record.status_sources.get("basic"),
        "standard_status_source": record.status_sources.get("standard"),
        "backup_present": record.backup_present,
        "backup_status": record.backup_status,
        "backup_status_label": status_label(record.backup_status),
        "backup_previous_date": record.backup_previous_date,
        "backup_change_summary": record.backup_change_summary,
        "cpu_percent": record.cpu_percent,
        "memory_percent": record.memory_percent,
        "cpu_delta": None,
        "memory_delta": None,
        "risk_count": len(device_risks),
        "worst_severity": None if worst is None else worst.get("severity"),
        "device_score": device_score(device_risks),
        "parse_warning_count": len(record.parse_warnings),
        "outcome": (
            "risk"
            if device_risks
            else ("parse_warning" if record.parse_warnings else "ok")
        ),
    }


def _charts(
    inspected: list[dict[str, Any]],
    risks: list[dict[str, Any]],
) -> dict[str, Any]:
    inspected_ids = {row["device_id"] for row in inspected}
    fail_ids = {
        r["device_id"]
        for r in risks
        if r.get("code") == "collect_fail" and r.get("device_id") in inspected_ids
    }
    alarm_ids = {
        r["device_id"]
        for r in risks
        if str(r.get("code") or "").startswith("alarm_")
        and r.get("device_id") in inspected_ids
    }
    risk_ids = {
        r["device_id"] for r in risks if r.get("device_id") in inspected_ids
    }
    pie_fail = len(fail_ids)
    pie_alarm = len(alarm_ids - fail_ids)
    pie_other = len(risk_ids - fail_ids - alarm_ids)
    pie_ok = sum(1 for row in inspected if row.get("outcome") == "ok")
    pie_parse = sum(1 for row in inspected if row.get("outcome") == "parse_warning")
    outcome = [
        {"key": "ok", "label": "正常", "value": pie_ok},
        {"key": "fail", "label": "采集失败", "value": pie_fail},
        {"key": "alarm", "label": "有告警", "value": pie_alarm},
        {"key": "other", "label": "其他异常", "value": pie_other},
        {"key": "parse_warning", "label": "解析待确认", "value": pie_parse},
    ]
    severity = [
        {
            "key": level,
            "label": level,
            "value": sum(1 for r in risks if r.get("severity") == level),
        }
        for level in ("P0", "P1", "P2", "P3")
    ]
    return {"outcome": outcome, "severity": severity}


def analyze_day(
    snapshot: DaySnapshot,
    *,
    generated_at: datetime | None = None,
    thresholds: Thresholds | None = None,
) -> dict[str, Any]:
    """Build the analysis.json object from a DaySnapshot."""
    t = thresholds if thresholds is not None else get_thresholds(None)
    generated = generated_at or datetime.now()
    risks: list[dict[str, Any]] = []
    alarm_lines: list[dict[str, Any]] = []
    risks_by_device: dict[str, list[dict[str, Any]]] = {}
    for rec in snapshot.devices:
        device_risks, device_alarms = collect_risks(rec, thresholds=t)
        risks_by_device[rec.device_id] = device_risks
        risks.extend(device_risks)
        alarm_lines.extend(device_alarms)
    risks.sort(
        key=lambda row: (
            _SEV_ORDER.get(str(row.get("severity")), 9),
            str(row.get("hostname") or ""),
            str(row.get("code") or ""),
        )
    )
    alarm_lines.sort(
        key=lambda row: (
            _SEV_ORDER.get(str(row.get("severity")), 9),
            str(row.get("hostname") or ""),
            str(row.get("sample") or ""),
        )
    )

    fail_ids = {
        rec.device_id
        for rec in snapshot.devices
        if any(rec.statuses.get(name) == "fail" for name in PROFILES)
    }
    alarm_ids = {
        r["device_id"]
        for r in risks
        if str(r.get("code") or "").startswith("alarm_")
    }
    resource_ids = {
        rec.device_id
        for rec in snapshot.devices
        if (rec.cpu_percent is not None and rec.cpu_percent >= t.cpu_p3_percent)
        or (rec.memory_percent is not None and rec.memory_percent >= t.mem_p3_percent)
    }
    ntp_ids = {
        rec.device_id for rec in snapshot.devices if rec.ntp_synchronized is False
    }
    backup_ids = {
        rec.device_id
        for rec in snapshot.devices
        if rec.backup_applicable and not rec.backup_present
    }

    inspected_recs = [rec for rec in snapshot.devices if _was_inspected(rec)]
    inspected = [_roster_row(rec, risks_by_device.get(rec.device_id, [])) for rec in inspected_recs]
    healthy_n, healthy_pct = fleet_health((rec.device_id for rec in inspected_recs), risks)
    backup_targets = [rec for rec in inspected_recs if rec.backup_applicable]
    backup_ok = sum(1 for rec in backup_targets if rec.backup_present)
    backup_missing_n = len(backup_targets) - backup_ok
    backup_changed_n = sum(1 for rec in backup_targets if rec.backup_status == STATUS_CHANGED)
    backup_unchanged_n = sum(
        1 for rec in backup_targets if rec.backup_status == STATUS_UNCHANGED
    )
    if not backup_targets:
        backup_summary = "当日无配置备份判定对象。"
    elif backup_missing_n == 0:
        backup_summary = (
            f"参与采集及巡检的 {len(backup_targets)} 台设备均已完成配置备份。"
        )
    else:
        backup_summary = (
            f"参与采集及巡检的 {len(backup_targets)} 台设备中，"
            f"{backup_ok} 台已完成配置备份，{backup_missing_n} 台缺失。"
        )
    if backup_changed_n:
        backup_summary += f" 相对上一备份日有 {backup_changed_n} 台配置变更。"
    elif backup_unchanged_n and backup_missing_n == 0:
        backup_summary += " 与上一备份日对比无配置变更。"

    analysis = {
        "date": snapshot.day.isoformat(),
        "generated_at": generated.strftime("%Y-%m-%d %H:%M:%S"),
        "inventory_total": len(snapshot.inventory),
        "inspected_count": len(inspected),
        "profiles": {
            "basic": _profile_block(snapshot, "basic"),
            "standard": _profile_block(snapshot, "standard"),
        },
        "healthy_devices": healthy_n,
        "healthy_rate": healthy_pct,
        "risk_level": _risk_level(risks),
        "counts": {
            "fail_devices": len(fail_ids),
            "alarm_devices": len(alarm_ids),
            "resource_high": len(resource_ids),
            "ntp_unsync": len(ntp_ids),
            "backup_missing": len(backup_ids),
            "backup_changed": backup_changed_n,
            "inspected": len(inspected),
            "ok_devices": sum(1 for row in inspected if row.get("outcome") == "ok"),
            "parse_warning_devices": sum(
                1 for row in inspected if row.get("outcome") == "parse_warning"
            ),
            "risk_devices": sum(
                1 for row in inspected if row.get("outcome") == "risk"
            ),
        },
        "risks": risks,
        "alarm_lines": alarm_lines,
        "inspected": inspected,
        "charts": _charts(inspected, risks),
        "backup_summary": backup_summary,
        "recommendations": _recommendations(risks),
        "top_cpu": _top_metric(snapshot.devices, "cpu_percent"),
        "top_memory": _top_metric(snapshot.devices, "memory_percent"),
    }
    apply_day_trends(analysis, day=snapshot.day, root=snapshot.root)
    apply_risk_age(analysis, ntp_unsync_ids=ntp_ids)
    return analysis
