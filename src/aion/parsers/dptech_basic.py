"""Lightweight DPtech Conplat parsers for basic profile (stage 1)."""

from __future__ import annotations

import re
from typing import Any


def parse_dptech_basic(raw_outputs: dict[str, str]) -> dict[str, Any]:
    """
    Parse raw command outputs into structured identity / resources / interfaces.

    Missing or unparseable fields become null; never raises on format mismatch.
    """
    version_text = raw_outputs.get("version", "") or ""
    manuinfo_text = raw_outputs.get("device_manuinfo", "") or ""
    cpu_text = raw_outputs.get("cpu", "") or ""
    mem_text = raw_outputs.get("memory", "") or ""
    # Prefer L2/physical status table on switches; fall back to IP brief (LB).
    if_text = _pick_interface_text(
        raw_outputs.get("interface_status", "") or "",
        raw_outputs.get("interface_brief", "") or "",
    )

    identity = _parse_identity(version_text, manuinfo_text)
    resources = {
        "cpu": _parse_cpu(cpu_text),
        "memory": _parse_memory(mem_text),
    }
    interfaces = _parse_interfaces(if_text)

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
            "unknown command",
            "unrecognized",
            "incomplete command",
            "ambiguous command",
            "% error",
            "未知命令",
            "不完整",
        )
    )


def _is_interface_status_table(text: str) -> bool:
    if not text or not text.strip():
        return False
    return bool(
        re.search(r"^The number of ports\s*:", text, re.IGNORECASE | re.MULTILINE)
        or re.search(r"^port-name\b.*\bstate\b", text, re.IGNORECASE | re.MULTILINE)
    )


def _pick_interface_text(*candidates: str) -> str:
    """Prefer ``show interface status`` when it returned a port table."""
    usable: list[str] = []
    for text in candidates:
        if not text or not text.strip():
            continue
        if _looks_like_cli_error(text):
            continue
        usable.append(text)
    if not usable:
        return candidates[0] if candidates else ""
    for text in usable:
        if _is_interface_status_table(text):
            return text
    return usable[0]


def _parse_interfaces(text: str) -> dict[str, Any]:
    if _is_interface_status_table(text):
        return _parse_interface_status(text)
    return _parse_interface_brief(text)


def _parse_identity(version_text: str, manuinfo_text: str) -> dict[str, Any]:
    identity: dict[str, Any] = {
        "hostname": None,
        "model": None,
        "software_version": None,
        "conplat_version": None,
        "software_release": None,
        "uptime": None,
        "serial_number": None,
        "serial_numbers": [],
    }

    # Software Release B311CM006D010P25PATCH34
    m = re.search(
        r"Software\s+Release\s+(\S+)",
        version_text,
        re.IGNORECASE,
    )
    if m:
        identity["software_release"] = m.group(1).strip()
        identity["software_version"] = m.group(1).strip()

    # Conplat Version is V100R007B00D010P25PATCH34
    m = re.search(
        r"Conplat\s+Version\s+is\s+(\S+)",
        version_text,
        re.IGNORECASE,
    )
    if m:
        identity["conplat_version"] = m.group(1).strip()
        if not identity["software_version"]:
            identity["software_version"] = m.group(1).strip()

    # ADX3000-TS-XI Uptime is 51 week(s), 4 day(s), ...
    m = re.search(
        r"^(\S.+?)\s+Uptime is\s+(.+)$",
        version_text,
        re.IGNORECASE | re.MULTILINE,
    )
    if m:
        left = m.group(1).strip()
        identity["uptime"] = m.group(2).strip()
        # left is typically model, e.g. ADX3000-TS-XI / ADX3000-GA-E
        if re.search(r"ADX|DPX|FW|LSW|DPtech", left, re.IGNORECASE):
            identity["model"] = left
        elif not identity["model"]:
            identity["model"] = left

    if not identity["uptime"]:
        m = re.search(
            r"Uptime is\s+(.+)$",
            version_text,
            re.IGNORECASE | re.MULTILINE,
        )
        if m:
            identity["uptime"] = m.group(1).strip()

    # Model fallback from manuinfo device_name
    if not identity["model"]:
        m = re.search(
            r"device_name\s*[:：]\s*(\S+)",
            manuinfo_text,
            re.IGNORECASE,
        )
        if m:
            identity["model"] = m.group(1).strip()

    # Serial numbers: version "Serial Number:" and manuinfo device_serial_number.
    # Use [ \t]* (not \s*) after ':' so empty values do not capture the next line
    # (e.g. manu_serial_number:\nproduct_oid:...).
    serials: list[str] = []
    for pattern, text in (
        (r"Serial[ \t]+Number[ \t]*[:：][ \t]*(\S+)", version_text),
        (r"device_serial_number[ \t]*[:：][ \t]*(\S+)", manuinfo_text),
        (r"manu_serial_number[ \t]*[:：][ \t]*(\S+)", manuinfo_text),
        (r"\(SERIAL\)(\S+)", version_text),
    ):
        for found in re.findall(pattern, text, re.IGNORECASE):
            cleaned = found.strip().rstrip(",")
            if (
                cleaned
                and cleaned.upper() not in ("N/A", "NONE", "NULL", "-")
                and ":" not in cleaned
                and cleaned not in serials
            ):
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
    if not text.strip() or _looks_like_cli_error(text):
        return result

    # Prefer "N% in last 30 seconds" (box and multi-slot Conplat)
    thirty_sec = re.findall(
        r"(\d+(?:\.\d+)?)\s*%\s+in\s+last\s+30\s+seconds",
        text,
        re.IGNORECASE,
    )
    if thirty_sec:
        values = [float(v) for v in thirty_sec]
        result["system_cpu_usage_percent"] = max(values)
        result["raw_summary"] = (
            f"max 30s across slots: {result['system_cpu_usage_percent']}%"
        )

    if result["system_cpu_usage_percent"] is None:
        one_min = re.findall(
            r"(\d+(?:\.\d+)?)\s*%\s+in\s+last\s+1\s+minute",
            text,
            re.IGNORECASE,
        )
        if one_min:
            values = [float(v) for v in one_min]
            result["system_cpu_usage_percent"] = max(values)
            result["raw_summary"] = (
                f"max 1m across slots: {result['system_cpu_usage_percent']}%"
            )

    if result["system_cpu_usage_percent"] is None:
        for pat in (
            # LSW6600: "The CPU usage is 1(%)."
            r"(?:The\s+)?CPU\s+usage\s+is\s+(\d+(?:\.\d+)?)\s*(?:\(%\)|%)",
            r"CPU\s+usage\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
            r"CpuUtil\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        ):
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                result["system_cpu_usage_percent"] = float(m.group(1))
                result["raw_summary"] = m.group(0).strip()
                break

    # Per-slot details: "Slot 1(MAIN) CPU usage:"
    for m in re.finditer(
        r"Slot\s+(\d+)(?:\(([^)]+)\))?\s+CPU\s+usage\s*:",
        text,
        re.IGNORECASE,
    ):
        nearby = text[m.end() : m.end() + 200]
        m30 = re.search(
            r"(\d+(?:\.\d+)?)\s*%\s+in\s+last\s+30\s+seconds",
            nearby,
            re.IGNORECASE,
        )
        role = m.group(2) or ""
        label = f"Slot {m.group(1)}" + (f"({role})" if role else "")
        if m30:
            result["details"].append(f"{label}: {m30.group(1)}% (30s)")
        else:
            result["details"].append(m.group(0).strip())
        if len(result["details"]) >= 20:
            break

    # Single-box: no Slot headers — record first 30s line if no details yet
    if not result["details"] and thirty_sec:
        result["details"].append(f"30s: {thirty_sec[0]}%")
    elif not result["details"] and result["raw_summary"]:
        result["details"].append(result["raw_summary"])

    return result


def _parse_memory(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "memory_using_percent": None,
        "total": None,
        "used": None,
        "free": None,
        "raw_summary": None,
    }
    if not text.strip() or _looks_like_cli_error(text):
        return result

    # Usage : 12%
    m = re.search(
        r"Usage\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        text,
        re.IGNORECASE,
    )
    if m:
        result["memory_using_percent"] = float(m.group(1))
        result["raw_summary"] = m.group(0).strip()

    # Total / Used / Available Memory : N KB
    for key, pat in (
        (
            "total",
            r"Total\s+Memory\s*[:：]\s*(\d+)\s*([A-Za-z]+)?",
        ),
        (
            "used",
            r"Total\s+Used\s+Memory\s*[:：]\s*(\d+)\s*([A-Za-z]+)?",
        ),
        (
            "free",
            r"Available\s+Memory\s*[:：]\s*(\d+)\s*([A-Za-z]+)?",
        ),
    ):
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            unit = (m.group(2) or "KB").strip()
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


def _empty_interface_result() -> dict[str, Any]:
    return {
        "total": 0,
        "up": 0,
        "down": 0,
        "admin_down": 0,
        "other": 0,
        "error_in_sum": None,
        "error_out_sum": None,
        "interfaces_sample": [],
    }


def _classify_if_state(physical: str, protocol: str = "") -> str:
    tokens = {
        physical.replace("*", ""),
        protocol.replace("*", ""),
    }
    joined = f"{physical} {protocol}"
    if any(
        t in ("adm", "a-down", "administratively", "admin") for t in tokens
    ) or "adm" in joined:
        return "admin_down"
    if physical in ("up",) or (
        physical.startswith("up") and "down" not in physical
    ):
        return "up"
    if physical in ("down",) or physical.startswith("down"):
        return "down"
    if "up" in tokens and "down" not in tokens:
        return "up"
    if "down" in tokens:
        return "down"
    return "other"


def _parse_interface_status(text: str) -> dict[str, Any]:
    """
    Parse ``show interface status`` (LSW switch L2/physical table)::

      The number of ports: 54
      port-name speed inuti oututi duplex auto state VLAN description
      tengige0_0_0 1000M 4.74% 3.45% full disable up 10 CMCC1
      hundredgige0_0_24 100000M 0% 0% unknown unknown down 1 ...
    """
    result = _empty_interface_result()
    if not text.strip() or _looks_like_cli_error(text):
        return result

    up = down = admin_down = other = 0
    sample: list[dict[str, Any]] = []
    started = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if re.search(r"^port-name\b", stripped, re.IGNORECASE):
            started = True
            continue
        if re.match(
            r"^(The number of ports|port information|auto\b|Note|Legend|\*)",
            stripped,
            re.IGNORECASE,
        ):
            continue
        if not started:
            continue
        if "\x08" in line or re.fullmatch(r"[\s\x08.]+", line):
            continue
        parts = stripped.split()
        if not parts:
            continue
        name = parts[0]
        state_token = ""
        for tok in parts[1:]:
            low = tok.lower().replace("*", "")
            if low in ("up", "down", "adm", "a-down"):
                state_token = low
                break
        state = _classify_if_state(state_token)
        if state == "up":
            up += 1
        elif state == "down":
            down += 1
        elif state == "admin_down":
            admin_down += 1
        else:
            other += 1
        if len(sample) < 50:
            sample.append({"name": name, "state": state, "line": stripped})

    result.update(
        {
            "total": up + down + admin_down + other,
            "up": up,
            "down": down,
            "admin_down": admin_down,
            "other": other,
            "interfaces_sample": sample,
        }
    )
    return result


def _parse_interface_brief(text: str) -> dict[str, Any]:
    """
    Parse ``show ip interface brief`` table:

      Interface     Physical   Protocol     IP Address           Description
      bond0         up         up           1.1.1.1/30           心跳接口
      vlan-if1      down       down         --                   vlan-if1
    """
    result = _empty_interface_result()
    if not text.strip() or _looks_like_cli_error(text):
        return result

    lines = text.splitlines()
    data_lines: list[str] = []
    started = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Header
        if re.search(
            r"^Interface\b.*(?:Physical|Protocol|IP\s+Address)",
            stripped,
            re.IGNORECASE,
        ):
            started = True
            continue
        if re.match(r"^(Note|Legend|\*)", stripped, re.IGNORECASE):
            continue
        # Interface names: bondN, vlan-ifN, tengigeN_M, gigeN_M, methN_M, pppN, ...
        if started or re.match(
            r"^(bond|vlan-if|tengige|hundredgige|fortygige|gige|meth|ppp|"
            r"xge|ge|eth|loopback|null|tunnel|veth)\S*",
            stripped,
            re.IGNORECASE,
        ):
            started = True
            # Skip residual backspace/clear garbage lines from paging
            if "\x08" in line or re.fullmatch(r"[\s\x08.]+", line):
                continue
            data_lines.append(stripped)

    up = down = admin_down = other = 0
    sample: list[dict[str, Any]] = []

    for line in data_lines:
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        # Physical / Protocol are typically columns 1 and 2
        physical = parts[1].lower() if len(parts) > 1 else ""
        protocol = parts[2].lower() if len(parts) > 2 else ""
        state = _classify_if_state(physical, protocol)
        if state == "up":
            up += 1
        elif state == "down":
            down += 1
        elif state == "admin_down":
            admin_down += 1
        else:
            other += 1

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
