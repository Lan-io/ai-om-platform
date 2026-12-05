"""Lightweight H3C Comware parsers for basic profile (stage 1)."""

from __future__ import annotations

import re
from typing import Any


def parse_h3c_basic(raw_outputs: dict[str, str]) -> dict[str, Any]:
    """
    Parse raw command outputs into structured identity / resources / interfaces.

    Missing or unparseable fields become null; never raises on format mismatch.
    """
    version_text = raw_outputs.get("version", "") or ""
    manuinfo_text = raw_outputs.get("device_manuinfo", "") or ""
    cpu_text = raw_outputs.get("cpu", "") or ""
    mem_text = raw_outputs.get("memory", "") or ""
    # Prefer whichever interface table actually returned data (CMW7 vs CMW5 syntax).
    if_text = _pick_interface_text(
        raw_outputs.get("interface_brief", "") or "",
        raw_outputs.get("brief_interface", "") or "",
    )

    identity = _parse_identity(version_text, manuinfo_text)
    resources = {
        "cpu": _parse_cpu(cpu_text),
        "memory": _parse_memory(mem_text),
    }
    interfaces = _parse_interface_brief(if_text)

    return {
        "identity": identity,
        "resources": resources,
        "interfaces": interfaces,
    }


def _looks_like_cli_error(text: str) -> bool:
    lower = text.lower()
    return any(
        token in lower
        for token in (
            "wrong parameter",
            "unrecognized",
            "incomplete command",
            "ambiguous command",
            "% error",
            "未知命令",
            "不完整",
        )
    )


# Comware prints route mode, then bridge mode, in one brief. After the first
# Interface header, later legend lines are not rows. "Link: ADM - ..." would
# otherwise count as administratively down.
_BRIEF_NOISE_RE = re.compile(
    r"^(?:"
    r"Brief information\b"
    r"|The brief information\b"
    r"|Link\s*:"
    r"|Protocol\s*:"
    r"|Speed\s+or\s+Duplex\s*:"
    r"|Speed\s*:"
    r"|Duplex\s*:"
    r"|Type\s*:"
    r")",
    re.IGNORECASE,
)


def _pick_interface_text(*candidates: str) -> str:
    """Return the first candidate that looks like an interface table."""
    usable: list[str] = []
    for text in candidates:
        if not text or not text.strip():
            continue
        if _looks_like_cli_error(text):
            continue
        usable.append(text)
    if not usable:
        return candidates[0] if candidates else ""
    # Prefer text that actually contains interface-like rows
    for text in usable:
        if re.search(
            r"^(?:GE|GigabitEthernet|XGE|Vlan|NULL|InLoop|Bridge-Aggregation|RAGG)\S*",
            text,
            re.IGNORECASE | re.MULTILINE,
        ):
            return text
    return usable[0]


def _parse_identity(version_text: str, manuinfo_text: str) -> dict[str, Any]:
    identity: dict[str, Any] = {
        "hostname": None,
        "model": None,
        "software_version": None,
        "comware_version": None,
        "uptime": None,
        "serial_number": None,
        "serial_numbers": [],
    }

    # H3C Comware Software, Version 7.1.070, Release 2612P06
    # Comware Software, Version 5.20, Release 2208
    m = re.search(
        r"(?:H3C\s+)?Comware\s+(?:Platform\s+)?Software[,\s]+Version\s+([^\r\n]+)",
        version_text,
        re.IGNORECASE,
    )
    if m:
        identity["comware_version"] = m.group(1).strip()
        identity["software_version"] = m.group(1).strip()

    # Fallback: "Software Version 7.1.070, Release ..."
    if not identity["software_version"]:
        m = re.search(
            r"Software\s+Version\s*[:：]?\s*([^\r\n]+)",
            version_text,
            re.IGNORECASE,
        )
        if m:
            identity["software_version"] = m.group(1).strip()

    # Uptime: "H3C S10506 uptime is 10 weeks, 2 days, 3 hours, 4 minutes"
    # or "uptime is ..."
    m = re.search(
        r"^(\S.+?)\s+uptime is\s+(.+)$",
        version_text,
        re.IGNORECASE | re.MULTILINE,
    )
    if m:
        left = m.group(1).strip()
        identity["uptime"] = m.group(2).strip()
        # left often includes model, e.g. "H3C S10506"
        if re.search(r"\bS\d", left, re.IGNORECASE) or left.upper().startswith("H3C"):
            identity["model"] = left
    if not identity["uptime"]:
        m = re.search(r"uptime is\s+(.+)$", version_text, re.IGNORECASE | re.MULTILINE)
        if m:
            identity["uptime"] = m.group(1).strip()

    # Model from version lines: "H3C S10506" / "Switch S10506"
    if not identity["model"]:
        m = re.search(
            r"\b(H3C\s+S\S+|S\d{4,}\S*)\b",
            version_text,
            re.IGNORECASE,
        )
        if m:
            identity["model"] = m.group(1).strip()

    # Serial numbers from display device manuinfo
    # DEVICE_SERIAL_NUMBER : 210235A2J...
    # DEVICE SERIAL NUMBER: ...
    serials: list[str] = []
    for pattern in (
        r"DEVICE[_\s]*SERIAL[_\s]*NUMBER\s*[:：]\s*(\S+)",
        r"SERIAL[_\s]*NUMBER\s*[:：]\s*(\S+)",
        r"Product Serial Number\s*[:：]\s*(\S+)",
    ):
        for found in re.findall(pattern, manuinfo_text, re.IGNORECASE):
            cleaned = found.strip().rstrip(",")
            if cleaned and cleaned.upper() not in ("N/A", "NONE", "NULL") and cleaned not in serials:
                serials.append(cleaned)

    # Also try version text for serial
    for found in re.findall(
        r"(?:DEVICE[_\s]*)?SERIAL[_\s]*NUMBER\s*[:：]\s*(\S+)",
        version_text,
        re.IGNORECASE,
    ):
        cleaned = found.strip().rstrip(",")
        if cleaned and cleaned not in serials:
            serials.append(cleaned)

    identity["serial_numbers"] = serials
    if serials:
        identity["serial_number"] = serials[0]

    return identity


def _parse_cpu(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "system_cpu_usage_percent": None,
        "details": [],
        "raw_summary": None,
    }
    if not text.strip():
        return result

    # Prefer "N% in last 5 seconds" (Comware multi-slot style)
    five_sec = re.findall(
        r"(\d+(?:\.\d+)?)\s*%\s+in\s+last\s+5\s+seconds",
        text,
        re.IGNORECASE,
    )
    if five_sec:
        values = [float(v) for v in five_sec]
        # Use max across slots as system headline (conservative for capacity)
        result["system_cpu_usage_percent"] = max(values)
        result["raw_summary"] = f"max 5s across slots: {result['system_cpu_usage_percent']}%"

    if result["system_cpu_usage_percent"] is None:
        patterns = [
            r"CPU\s+usage\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
            r"(?:Current|Average)\s+CPU\s+usage\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%",
            r"CpuUtil\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                result["system_cpu_usage_percent"] = float(m.group(1))
                result["raw_summary"] = m.group(0).strip()
                break

    # Comware table style:
    # Slot  CPU  5Sec  1Min  5Min
    # 1     0    3%    2%    2%
    if result["system_cpu_usage_percent"] is None:
        for line in text.splitlines():
            m = re.match(
                r"^\s*(\d+)\s+(\d+)\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%",
                line,
            )
            if m:
                result["system_cpu_usage_percent"] = float(m.group(3))
                result["raw_summary"] = line.strip()
                break

    # Per-slot summaries:
    #   CMW7: "Slot 0 CPU 0 CPU usage:" + "x% in last 5 seconds"
    #   CMW5: "Slot 1 CPU usage:" + "x% in last 5 seconds"
    for m in re.finditer(
        r"Slot\s+(\d+)\s+CPU(?:\s+(\d+))?\s+usage\s*:",
        text,
        re.IGNORECASE,
    ):
        nearby = text[m.end() : m.end() + 200]
        m5 = re.search(
            r"(\d+(?:\.\d+)?)\s*%\s+in\s+last\s+5\s+seconds",
            nearby,
            re.IGNORECASE,
        )
        cpu_idx = m.group(2) or "0"
        if m5:
            result["details"].append(
                f"Slot {m.group(1)} CPU {cpu_idx}: {m5.group(1)}% (5s)"
            )
        else:
            result["details"].append(m.group(0).strip())
        if len(result["details"]) >= 20:
            break

    return result


def _parse_memory(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "memory_using_percent": None,
        "total": None,
        "used": None,
        "free": None,
        "raw_summary": None,
        "slots": [],
    }
    if not text.strip():
        return result

    # Comware 7 multi-slot style (KB):
    #   Mem:  Total  Used  Free  Shared  Buffers  Cached  FreeRatio
    #   Mem:  999900 499328 500572 0 4 28940 50.1%
    mem_rows: list[dict[str, Any]] = []
    for m in re.finditer(
        r"Mem:\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+(?:\.\d+)?)\s*%",
        text,
        re.IGNORECASE,
    ):
        total_v = int(m.group(1))
        used_v = int(m.group(2))
        free_v = int(m.group(3))
        free_ratio = float(m.group(7))
        using_pct = round(100.0 - free_ratio, 2)
        mem_rows.append(
            {
                "total_kb": total_v,
                "used_kb": used_v,
                "free_kb": free_v,
                "free_ratio_percent": free_ratio,
                "using_percent": using_pct,
                "raw": m.group(0).strip(),
            }
        )

    if mem_rows:
        result["slots"] = mem_rows
        # Aggregate: sum totals; headline using% from busiest slot (highest using)
        sum_total = sum(r["total_kb"] for r in mem_rows)
        sum_used = sum(r["used_kb"] for r in mem_rows)
        sum_free = sum(r["free_kb"] for r in mem_rows)
        result["total"] = f"{sum_total} KB"
        result["used"] = f"{sum_used} KB"
        result["free"] = f"{sum_free} KB"
        result["memory_using_percent"] = max(r["using_percent"] for r in mem_rows)
        result["raw_summary"] = (
            f"slots={len(mem_rows)} max_using={result['memory_using_percent']}% "
            f"total={sum_total}KB used={sum_used}KB"
        )
        return result

    # FreeRatio / Used Rate style (single value)
    for pat in (
        r"Used\s*Rate\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        r"Memory\s+usage\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        r"UsedRatio\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%",
        r"FreeRatio\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%",
    ):
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            value = float(m.group(1))
            if "free" in pat.lower():
                result["memory_using_percent"] = round(100.0 - value, 2)
            else:
                result["memory_using_percent"] = value
            result["raw_summary"] = m.group(0).strip()
            break

    # Older table row: Slot CPU Total Used Free ... FreeRatio
    if result["memory_using_percent"] is None:
        for line in text.splitlines():
            m = re.search(
                r"^\s*\d+\s+\d+\s+(\d+)\s+(\d+)\s+(\d+)\b.*?(\d+(?:\.\d+)?)\s*%\s*$",
                line,
            )
            if m:
                result["total"] = m.group(1)
                result["used"] = m.group(2)
                result["free"] = m.group(3)
                last_pct = float(m.group(4))
                total, used = int(m.group(1)), int(m.group(2))
                if total > 0:
                    # LAN-172: the row states Total and Used; derive the percentage
                    # from them instead of guessing whether the last column is a
                    # free or a used ratio ("> 50 means free" inverted a busy box).
                    result["memory_using_percent"] = round(used * 100.0 / total, 2)
                elif "freeratio" in text.lower():
                    result["memory_using_percent"] = round(100.0 - last_pct, 2)
                else:
                    result["memory_using_percent"] = last_pct
                result["raw_summary"] = line.strip()
                break

    # CMW5 single-box style (horizontal whitespace only — never cross lines):
    #   System Total Memory(bytes): 79813760
    #   Total Used Memory(bytes): 51191700
    #   Used Rate: 64%
    for key, pat in (
        (
            "total",
            r"(?:System[ \t]+)?Total[ \t]+Memory(?:[ \t]*\([ \t]*bytes[ \t]*\))?[ \t]*[:：][ \t]*(\d+)(?:[ \t]+([A-Za-z]+))?",
        ),
        (
            "used",
            r"(?:Total[ \t]+)?Used[ \t]+Memory(?:[ \t]*\([ \t]*bytes[ \t]*\))?[ \t]*[:：][ \t]*(\d+)(?:[ \t]+([A-Za-z]+))?",
        ),
        (
            "free",
            r"Free[ \t]+Memory(?:[ \t]*\([ \t]*bytes[ \t]*\))?[ \t]*[:：][ \t]*(\d+)(?:[ \t]+([A-Za-z]+))?",
        ),
    ):
        if result[key] is not None:
            continue
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            unit = (m.group(2) or "bytes").strip()
            result[key] = f"{m.group(1)} {unit}"

    if (
        result["memory_using_percent"] is None
        and result["total"]
        and result["used"]
    ):
        try:
            total_n = float(re.match(r"[\d.]+", str(result["total"])).group(0))  # type: ignore[union-attr]
            used_n = float(re.match(r"[\d.]+", str(result["used"])).group(0))  # type: ignore[union-attr]
            if total_n > 0:
                result["memory_using_percent"] = round(used_n / total_n * 100.0, 2)
        except (AttributeError, ValueError, ZeroDivisionError):
            pass

    return result


def _parse_interface_brief(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "total": 0,
        "up": 0,
        "down": 0,
        "admin_down": 0,
        "other": 0,
        "error_in_sum": None,
        "error_out_sum": None,
        "interfaces_sample": [],
    }
    if not text.strip() or _looks_like_cli_error(text):
        return result

    lines = text.splitlines()
    data_lines: list[str] = []
    started = False
    for line in lines:
        stripped = line.strip()
        if not stripped or _BRIEF_NOISE_RE.match(stripped):
            continue
        # Headers (CMW7 brief / CMW5 "The brief information..." / column titles)
        if re.search(
            r"^Interface\b|Link/Protocol|PHY\s+Protocol|Protocol-link|Link-type|"
            r"The brief information",
            stripped,
            re.IGNORECASE,
        ):
            started = True
            continue
        if re.match(
            r"^(InUti|OutUti|Legend|Note|\*|Speed\s+Duplex)",
            stripped,
            re.IGNORECASE,
        ):
            continue
        if started or re.match(
            r"^(GE|GigabitEthernet|XGE|Ten-GigabitEthernet|TenGigE|"
            r"40GE|100GE|25GE|M-GigabitEthernet|MGE|"
            r"Bridge-Aggregation|Route-Aggregation|Aggregation|BAGG|RAGG|"
            r"Vlan-interface|Vlanif|Vlan\d*|LoopBack|NULL|InLoopBack|InLoop|"
            r"Register-Tunnel|Tunnel|Ethernet|FGE)",
            stripped,
            re.IGNORECASE,
        ):
            started = True
            data_lines.append(stripped)

    up = down = admin_down = other = 0
    sample: list[dict[str, Any]] = []

    for line in data_lines:
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        # CMW7: Interface Link Protocol ...
        # CMW5 bridge: GE1/0/1 UP 100M(a) full(a) access 10  (Link is col 2)
        # CMW5 route:  Vlan10 UP UP(spoofing) ETHERNET 1.2.3.4
        link = parts[1].lower() if len(parts) > 1 else ""
        protocol = parts[2].lower() if len(parts) > 2 else ""

        tokens = {link.replace("*", ""), protocol.replace("*", "")}
        joined = f"{link} {protocol}"

        if any(t in ("adm", "a-down", "administratively") for t in tokens) or "adm" in joined:
            admin_down += 1
            state = "admin_down"
        elif link in ("up",) or (link.startswith("up") and "down" not in link):
            # Bridge-mode rows only expose Link; treat UP as up even if next col is speed
            up += 1
            state = "up"
        elif link in ("down",) or link.startswith("down"):
            down += 1
            state = "down"
        elif "up" in tokens and "down" not in tokens:
            up += 1
            state = "up"
        elif "down" in tokens:
            down += 1
            state = "down"
        else:
            other += 1
            state = "other"

        if len(sample) < 50:
            sample.append({"name": name, "state": state, "line": line})

    total = up + down + admin_down + other
    result.update(
        {
            "total": total,
            "up": up,
            "down": down,
            "admin_down": admin_down,
            "other": other,
            "interfaces_sample": sample,
        }
    )
    return result
