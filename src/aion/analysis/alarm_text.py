"""Parse vendor alarm sample lines into kind / level / operator copy.

Vendor-agnostic keywords plus embedded Critical/Major/Warning/INFO/ERROR.
Never calls a model. Not a full OID dictionary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SNIPPET_MAX = 180

# Skip H3C/Huawei table banners, not real alarms.
_HEADER = re.compile(
    r"^\s*(Chassis\s+Slot|Slot\s+CPU|Level\s+Info)\b",
    re.IGNORECASE,
)
_HW_TRIPLET = re.compile(
    r"/(hw[A-Za-z0-9]+)/(Critical|Major|Minor|Warning|Info)/",
    re.IGNORECASE,
)
# LAN-172: H3C EMERGENCY / ALERT and Huawei Minor were not level words, so the level
# fell through to whatever word the description held. The added words are matched
# case-sensitively (table column spelling) so prose such as "temperature alert" does
# not become a level.
_LEVEL_WORD = re.compile(
    r"\b(CRITICAL|FATAL|ERROR|MAJOR|WARNING|WARN|INFO|(?-i:EMERGENCY|ALERT|MINOR|Minor))\b",
    re.IGNORECASE,
)
_ENTITY = re.compile(
    r'EntPhysicalName\s*=\s*"?([^",\)]+)',
    re.IGNORECASE,
)
_IFACE = re.compile(
    r"\b((?:Ten-Gigabit|XGigabit|Gigabit|FortyGig|HundredGig)?Ethernet\S+|"
    r"40GE\S+|100GE\S+|XGE\S+|GE\d+\S*|tengige\S+|xgige\S+|gige\S+)",
    re.IGNORECASE,
)
_HUMAN = re.compile(
    r"(The (?:chassis|optical module|port|physical status)\b[^.]*(?:\.|$))",
    re.IGNORECASE,
)
_H3C_TAIL = re.compile(
    r"\b(?:INFO|ERROR|WARNING|WARN|MAJOR|CRITICAL|(?-i:EMERGENCY|ALERT|MINOR|Minor))\b\s+(.*\S)",
    re.IGNORECASE,
)
_IF_LOG = re.compile(
    r"Interface\s+(\S+)\s+has turned into\s+(DOWN|UP)\b",
    re.IGNORECASE,
)
# H3C: "Ten-GigabitEthernet1/0/24 link status is DOWN."
_H3C_LINK_LOG = re.compile(
    r"(\S+)\s+link status is\s+(DOWN|UP)\b",
    re.IGNORECASE,
)
# DPtech syslog: "接口tengige1_0_1当前状态:down"
_DPTECH_IF_STATE = re.compile(
    r"接口(\S+?)当前状态\s*[:：]\s*(down|up)\b",
    re.IGNORECASE,
)
_DPTECH_IF_CLOSE = re.compile(
    r"关闭接口(\S+?)的链路",
    re.IGNORECASE,
)
# Generic "iface … DOWN" (H3C admin-down, DPtech English, mixed vendors).
_IF_DOWN_LINE = re.compile(
    r"(?:"
    r"(?:ten-?gigabit|xgigabit|gigabit|fortygig|hundredgig)?ethernet\S*"
    r"|40ge\S*|100ge\S*|xge\S*|ge\d+\S*"
    r"|tengige\S*|xgige\S*|gige\S*"
    r")\s+(?:is\s+)?(?:administratively\s+)?down\b"
    r"|interface\s+\S+\s+(?:is\s+|has\s+)?(?:administratively\s+)?down\b",
    re.IGNORECASE,
)
_SHUTDOWN = re.compile(
    r'PortDownReason\s*=\s*"?SHUTDOWN"?|'
    r"\badministrative(?:ly)?\s+(?:shutdown|down)\b",
    re.IGNORECASE,
)
_EMPTY_OPTIC = re.compile(
    r"optical\s+module\s+is\s+removed|hwOpticalRemove|"
    r"TRANSCEIVER_OFFLINE|transceiver\s+offline|no\s+optical\s+module",
    re.IGNORECASE,
)
_LINK_FAULT = re.compile(
    r"PCS_HIGHBER|PCS_UNLOCK|LOCAL_FAULT|HIGHBER|CRC|NEGOTIATION_FAIL|LOS\b",
    re.IGNORECASE,
)
_RESUMED = re.compile(r"\bresumed\b|\bcleared\b|NODERESUME", re.IGNORECASE)
# LAN-172 (owner-delegated decision): an OSPF interface that changes INTO a working
# state (OSPF-MIB ospfIfState pointToPoint(4) / designatedRouter(5) /
# backupDesignatedRouter(6) / otherDesignatedRouter(7), or their names) is a
# recovery, not a problem. Down / waiting / loopback / unknown stay P2.
_OSPF_IF_UP = re.compile(
    r"\bIfState\s*[=:]\s*(?:[4-7]\b|PointToPoint\b|P2P\b|DR\b|BDR\b|DROther\b|"
    r"DesignatedRouter\b|BackupDesignatedRouter\b|OtherDesignatedRouter\b)",
    re.IGNORECASE,
)

_INTERFACE_KINDS = frozenset(
    {
        "port_down",
        "optical_remove",
        "optical_invalid",
        "optical_rx_low",
        "half_duplex",
    }
)

_KIND_COPY: dict[str, dict[str, str]] = {
    "half_duplex": {
        "title": "接入端口半双工",
        "impact": "该端口工作在半双工，吞吐下降且易冲突，通常只影响本口终端，不拖垮整网。",
        "recommendation": "核对对端网卡/协商；打印机等半双工终端可保持现状。",
    },
    "power_absent": {
        "title": "电源槽位空置（INFO）",
        "impact": "告警级别为 INFO，表示该槽未插电源，多为冗余位空置，不是在供电模块故障。",
        "recommendation": "对照电源冗余设计；仅当该槽本应在线时再补件。",
    },
    "power_fault": {
        "title": "电源模块故障",
        "impact": "在用电电源报故障，冗余下降，再故障可能导致整框掉电。",
        "recommendation": "尽快更换故障电源并核对输入与告警是否清除。",
    },
    "chassis_fail": {
        "title": "机框部分故障",
        "impact": "机框硬件部分失败，可能影响整框转发或管理平面。",
        "recommendation": "按框号核查板卡/电源/风扇，联系维保处理未恢复项。",
    },
    "optical_invalid": {
        "title": "光模块失效",
        "impact": "光模块已失效，对应链路不可用或质量劣化。",
        "recommendation": "更换失效光模块并测量收光；确认对端是否关闭。",
    },
    "optical_rx_low": {
        "title": "光模块收光偏低",
        "impact": "近期日志报收光过低，链路可能闪断或劣化。",
        "recommendation": "测量收发光并检查尾纤/对端；排除计划关口后处理。",
    },
    "optical_remove": {
        "title": "光模块已拔出",
        "impact": "光模块不在位。空口视为计划内，不作为故障。",
        "recommendation": "仅当该口本应在网时再回插或补模块。",
    },
    "port_down": {
        "title": "端口近期 Down",
        "impact": "近期日志/告警显示端口 Down，且不是手工 shutdown。",
        "recommendation": "按日志核对对端与线缆；排除计划关口后处理。",
    },
    "ospf_if_change": {
        "title": "OSPF 接口状态变化",
        "impact": "OSPF 邻接或接口状态改变，可能伴随链路中断。",
        "recommendation": "结合同刻端口 Down 核对对端与链路，确认是否已恢复。",
    },
    "other": {
        "title": "其它活跃告警",
        "impact": "设备仍有未结束告警，需按级别判断是否影响转发。",
        "recommendation": "对照告警名称与实体，排除已知空槽/空口后处理剩余项。",
    },
}

# Kind-specific rank beats a generic "any alarm is P1".
# INFO 空槽 / 接入半双工 远低于 机框/电源故障 / 光模块失效。
_KIND_SCORE: dict[str, tuple[str, int]] = {
    "chassis_fail": ("P1", 8),
    "power_fault": ("P1", 8),
    "optical_invalid": ("P1", 6),
    "optical_rx_low": ("P2", 3),
    "optical_remove": ("P2", 3),
    "port_down": ("P2", 3),
    "half_duplex": ("P3", 1),
    "ospf_if_change": ("P2", 3),
    "power_absent": ("P3", 1),
}

# LAN-172: syslog EMERGENCY / ALERT rank above CRITICAL and score as CRITICAL; Huawei
# Minor sits below Major and scores with Warning ("其它 Warning/INFO",
# docs/reporting.md). No new P levels or deductions.
_LEVEL_SCORE: dict[str, tuple[str, int]] = {
    "EMERGENCY": ("P1", 6),
    "ALERT": ("P1", 6),
    "CRITICAL": ("P1", 6),
    "FATAL": ("P1", 6),
    "ERROR": ("P1", 6),
    "MAJOR": ("P2", 3),
    "MINOR": ("P3", 1),
    "WARNING": ("P3", 1),
    "INFO": ("P3", 1),
    "UNKNOWN": ("P3", 1),
}


@dataclass(frozen=True)
class AlarmFinding:
    kind: str
    native_level: str
    snippet: str
    entity: str
    raw: str
    severity: str
    deduction: int
    title: str
    impact: str
    recommendation: str
    repeat_count: int = 1


def clip_text(text: str, limit: int = SNIPPET_MAX) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: max(0, limit - 1)] + "…"


def _normalize_level(word: str | None) -> str:
    key = (word or "").strip().upper()
    if key == "WARN":
        return "WARNING"
    if key in _LEVEL_SCORE:
        return key
    return "UNKNOWN"


def classify_kind(text: str) -> str:
    t = " ".join((text or "").lower().split())
    packed = t.replace(" ", "").replace("_", "")
    if "halfduplex" in packed or "half duplex" in t:
        return "half_duplex"
    # Recovery/cleared Rx-power lines are not a current problem.
    if ("rx pow" in t or "rx power" in t) and not _RESUMED.search(t):
        return "optical_rx_low"
    if "power" in t and "absent" in t:
        return "power_absent"
    if "power" in t and ("faulty" in t or re.search(r"\bfault\b", t)):
        return "power_fault"
    if "chassisfail" in packed or "chassis partially failed" in t:
        return "chassis_fail"
    if "ospfifstatechange" in packed or "non-virtual interface changes" in t:
        return "ospf_if_change"
    if "opticalinvalid" in packed or "optical module failed" in t:
        return "optical_invalid"
    if "opticalremove" in packed or "optical module is removed" in t:
        return "optical_remove"
    if (
        "portdown" in packed
        or "status of the port changed to down" in t
        or "turned into down" in t
        or "link status is down" in t
        or "changed to down" in t
        or re.search(r"当前状态\s*[:：]\s*down", t)
        or re.search(r"关闭接口\S+", t)
        or ("phyupdown" in packed and re.search(r"\bdown\b", t))
        or _IF_DOWN_LINE.search(t)
    ):
        return "port_down"
    return "other"


def normalize_ifname(name: str) -> str:
    # Strip hyphens first so Ten-GigabitEthernet and TenGigabitEthernet align.
    text = (name or "").strip().strip('"').lower().replace("-", "")
    for src, dst in (
        ("hundredgige", "100ge"),
        ("fortygige", "40ge"),
        ("tengigabitethernet", "te"),
        ("xgigabitethernet", "xge"),
        ("gigabitethernet", "ge"),
    ):
        text = text.replace(src, dst)
    return text


def is_shutdown_text(text: str) -> bool:
    return bool(_SHUTDOWN.search(text or ""))


def is_empty_optic_text(text: str) -> bool:
    return bool(_EMPTY_OPTIC.search(text or ""))


def is_unplanned_link_fault(text: str) -> bool:
    return bool(_LINK_FAULT.search(text or ""))


def score_finding(kind: str, native_level: str) -> tuple[str, int]:
    if kind in _KIND_SCORE:
        return _KIND_SCORE[kind]
    return _LEVEL_SCORE.get(native_level, ("P3", 1))


_NAMED_IF = re.compile(
    r"(?:IfName|InterfaceName|EntPhysicalName)\s*=\s*\"?([^,\"\s)]+)",
    re.IGNORECASE,
)
_OPTICAL_ID = re.compile(r"\bOptical\s*(\d+)\b", re.IGNORECASE)


def _entity(text: str) -> str:
    m = _ENTITY.search(text)
    if m:
        return m.group(1).strip().strip('"')
    named = _NAMED_IF.search(text)
    if named:
        return named.group(1).strip().strip('"')
    logged = _IF_LOG.search(text)
    if logged:
        return logged.group(1).strip()
    h3c = _H3C_LINK_LOG.search(text)
    if h3c:
        return h3c.group(1).strip()
    dp_state = _DPTECH_IF_STATE.search(text)
    if dp_state:
        return dp_state.group(1).strip()
    dp_close = _DPTECH_IF_CLOSE.search(text)
    if dp_close:
        return dp_close.group(1).strip()
    m = _IFACE.search(text)
    if m:
        return m.group(1).strip()
    opt = _OPTICAL_ID.search(text)
    if opt:
        return f"Optical{opt.group(1)}"
    return ""


def _snippet(text: str) -> str:
    human = _HUMAN.search(text)
    if human:
        return clip_text(human.group(1).rstrip("."))
    tail = _H3C_TAIL.search(text)
    if tail:
        return clip_text(tail.group(1).rstrip("."))
    return clip_text(text)


def _copy(kind: str, entity: str) -> dict[str, str]:
    base = dict(_KIND_COPY.get(kind) or _KIND_COPY["other"])
    if entity:
        extra = f" 涉及 {entity}。"
        if extra.strip() not in base["recommendation"]:
            base["recommendation"] = base["recommendation"].rstrip("。") + "。" + extra
    return base


def parse_alarm_line(line: str) -> AlarmFinding | None:
    text = (line or "").strip()
    if not text or _HEADER.match(text):
        return None
    if _RESUMED.search(text):
        return None
    kind = classify_kind(text)
    if kind == "ospf_if_change" and _OSPF_IF_UP.search(text):
        return None
    level_word: str | None = None
    hw = _HW_TRIPLET.search(text)
    if hw:
        level_word = hw.group(2)
    else:
        lvl = _LEVEL_WORD.search(text)
        if lvl:
            level_word = lvl.group(1)
    native = _normalize_level(level_word)
    severity, deduction = score_finding(kind, native)
    entity = _entity(text)
    copy = _copy(kind, entity)
    return AlarmFinding(
        kind=kind,
        native_level=native,
        snippet=_snippet(text),
        entity=entity,
        raw=text,
        severity=severity,
        deduction=deduction,
        title=copy["title"],
        impact=copy["impact"],
        recommendation=copy["recommendation"],
        repeat_count=1,
    )


def parse_alarm_samples(samples: list[str] | None) -> list[AlarmFinding]:
    out: list[AlarmFinding] = []
    for line in samples or []:
        if not isinstance(line, str):
            continue
        finding = parse_alarm_line(line)
        if finding is not None:
            out.append(finding)
    return out


def filter_planned_findings(
    findings: list[AlarmFinding],
    role: str | None = None,
) -> list[AlarmFinding]:
    """Drop planned/empty-face/access-HD noise. Keep real log/alarm faults.

    - 手工 shutdown 的端口：该口的 Down / 光模块拔出 / 失效一律忽略
    - 无光模块（拔出、TRANSCEIVER_OFFLINE）：视为计划空口
    - 接入交换机（role=access）半双工：忽略
    接口 Up/Down 只认告警/日志原文，不看配置快照。
    """
    shutdown_ports: set[str] = set()
    for item in findings:
        if is_shutdown_text(item.raw) and item.entity:
            shutdown_ports.add(normalize_ifname(item.entity))

    access = (role or "").strip().lower() == "access"
    kept: list[AlarmFinding] = []
    for item in findings:
        port = normalize_ifname(item.entity) if item.entity else ""
        if access and item.kind == "half_duplex":
            continue
        # Empty PSU slot (INFO "Power N is absent") is planned spare, not a fault.
        if item.kind == "power_absent":
            continue
        if port and port in shutdown_ports and item.kind in _INTERFACE_KINDS:
            continue
        # Planned admin-down / SHUTDOWN line itself (H3C Administratively DOWN).
        if item.kind == "port_down" and is_shutdown_text(item.raw):
            continue
        if item.kind == "optical_remove":
            continue
        if item.kind == "port_down" and is_empty_optic_text(item.raw):
            if not is_unplanned_link_fault(item.raw):
                continue
        if item.kind == "optical_invalid" and is_empty_optic_text(item.raw):
            if not is_unplanned_link_fault(item.raw):
                continue
        if item.kind == "other" and is_empty_optic_text(item.raw):
            continue
        kept.append(item)
    return kept


# Leading log timestamp up to the seconds field (Huawei "Aug 14 2026 16:08:18",
# H3C "%Aug 14 16:08:18", DPtech "| 2026-08-14 22:32:39").
_EVENT_TS = re.compile(r"^(.{0,40}?\d{1,2}:\d{2}:\d{2})")


def _port_event_key(item: AlarmFinding, index: int) -> str:
    """One Down event per port per second (LAN-172).

    Huawei writes IF_STATE and PORTDOWNINFO for the same Down in the same second;
    DPtech writes the state line and a link-state line. Counting lines doubled
    「当日 N 次」. A line without a timestamp stays its own event.
    """
    m = _EVENT_TS.match(item.raw or "")
    return m.group(1) if m else f"#line{index}"


def collapse_port_repeats(findings: list[AlarmFinding]) -> list[AlarmFinding]:
    """Same kind + same port → one row, one deduction; mark 当日 N 次 up/down."""
    events: dict[tuple[str, str], set[str]] = {}
    for index, item in enumerate(findings):
        port = normalize_ifname(item.entity)
        if item.kind == "port_down" and port:
            key = (item.kind, port)
            events.setdefault(key, set()).add(_port_event_key(item, index))
    counts = {key: len(stamps) for key, stamps in events.items()}

    seen: set[tuple[str, str]] = set()
    out: list[AlarmFinding] = []
    for item in findings:
        port = normalize_ifname(item.entity)
        if item.kind != "port_down" or not port:
            out.append(item)
            continue
        key = (item.kind, port)
        if key in seen:
            continue
        seen.add(key)
        n = counts.get(key, 1)
        if n <= 1:
            out.append(item)
            continue
        title = f"{item.title}（当日 {n} 次 up/down）"
        out.append(
            AlarmFinding(
                kind=item.kind,
                native_level=item.native_level,
                snippet=item.snippet,
                entity=item.entity,
                raw=item.raw,
                severity=item.severity,
                deduction=item.deduction,
                title=title,
                impact=item.impact,
                recommendation=item.recommendation,
                repeat_count=n,
            )
        )
    return out


_PORT_COUNT_SUFFIX = re.compile(r"（当日 \d+ 次 up/down）$")


def _port_down_base_title(title: str) -> str:
    base = _PORT_COUNT_SUFFIX.sub("", (title or "").strip()).strip()
    return base or "端口近期 Down"


def _safe_repeat(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if value is None:
        return 1
    if isinstance(value, int) and value >= 1:
        return value
    return None


def port_down_port_problem(port: str, count: int | None) -> str:
    """One port's Down sentence. ``count is None`` means the count is not known."""
    name = (port or "").strip() or "未知端口"
    if count is None:
        return f"端口近期 Down，{name}，次数见明细"
    return f"端口近期 Down（当日 {count} 次 up/down），{name}"


def _multi_port_down_problem(items: list[AlarmFinding]) -> str | None:
    """Group sentence for several Down ports.

    States the port count and the summed event count, then up to four
    ``name×count`` labels. Does not reuse the first port's count as the
    group total. Returns None when the items are not a multi-port Down
    group, so the single-port wording stays unchanged.
    """
    if len(items) < 2 or any(item.kind != "port_down" for item in items):
        return None
    base = _port_down_base_title(items[0].title)
    unclear = f"{base}，多个端口，次数见明细"
    order: list[str] = []
    counts: dict[str, int] = {}
    for item in items:
        name = (item.entity or "").strip()
        count = _safe_repeat(item.repeat_count)
        if not name or count is None:
            return unclear
        previous = counts.get(name)
        if previous is None:
            counts[name] = count
            order.append(name)
        elif previous != count:
            return unclear
    if len(order) < 2:
        return None
    total = sum(counts[name] for name in order)
    shown = "、".join(f"{name}×{counts[name]}" for name in order[:4])
    if len(order) > 4:
        shown += " 等"
    return f"{base}，{len(order)} 个端口共 {total} 次：{shown}"


def brief_problem(items: list[AlarmFinding]) -> str:
    """Short risk-table text: title + ports/entities, no raw log or OID dump.

    A multi-port Down group states how many ports and how many events, plus
    each shown port's own count. It does not prefix that list with the first
    port's 「当日 N 次」.
    """
    if not items:
        return ""
    grouped = _multi_port_down_problem(items)
    if grouped is not None:
        return grouped
    head = items[0]
    label = head.title
    if len(items) > 1 and not (head.repeat_count and head.repeat_count > 1):
        label = f"{head.title} ×{len(items)}"
    entities: list[str] = []
    for item in items:
        name = (item.entity or "").strip()
        if name and name not in entities:
            entities.append(name)
    if not entities:
        return label
    shown = "、".join(entities[:4])
    if len(entities) > 4:
        shown += " 等"
    return f"{label}，{shown}"


def group_findings(findings: list[AlarmFinding]) -> list[tuple[str, list[AlarmFinding]]]:
    """Keep first-seen kind order; one group per kind."""
    order: list[str] = []
    buckets: dict[str, list[AlarmFinding]] = {}
    for item in findings:
        if item.kind not in buckets:
            order.append(item.kind)
            buckets[item.kind] = []
        buckets[item.kind].append(item)
    return [(kind, buckets[kind]) for kind in order]
