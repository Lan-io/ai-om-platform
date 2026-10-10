"""Lightweight Huawei VRP parsers for basic profile (stage 1 only)."""

from __future__ import annotations

import re
from typing import Any


def parse_huawei_basic(raw_outputs: dict[str, str]) -> dict[str, Any]:
    """
    Parse raw command outputs into structured identity / resources / interfaces.

    Missing or unparseable fields become null; never raises on format mismatch.
    """
    version_text = raw_outputs.get("version", "") or ""
    esn_text = raw_outputs.get("esn", "") or ""
    cpu_text = raw_outputs.get("cpu", "") or ""
    mem_text = raw_outputs.get("memory", "") or ""
    if_text = raw_outputs.get("interface_brief", "") or ""

    identity = _parse_identity(version_text, esn_text)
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


def _parse_identity(version_text: str, esn_text: str) -> dict[str, Any]:
    identity: dict[str, Any] = {
        "hostname": None,
        "model": None,
        "software_version": None,
        "vrp_version": None,
        "uptime": None,
        "serial_number": None,
        "esns": [],
    }

    # VRP (R) software, Version 5.170 (S12700E V200R019C10SPC500)
    m = re.search(
        r"VRP(?:\s*\(R\))?\s*software,\s*Version\s+([^\r\n]+)",
        version_text,
        re.IGNORECASE,
    )
    if m:
        identity["vrp_version"] = m.group(1).strip()
        identity["software_version"] = m.group(1).strip()

    # Huawei Versatile Routing Platform Software
    # Often: "S12700E-8 Routing Switch uptime is ..."
    m = re.search(
        r"^(\S.+?)\s+uptime is\s+(.+)$",
        version_text,
        re.IGNORECASE | re.MULTILINE,
    )
    if m:
        left = m.group(1).strip()
        identity["uptime"] = m.group(2).strip()
        # left may be "S12700E-8 Routing Switch" or hostname-like
        identity["model"] = left

    # Alternative uptime forms
    if not identity["uptime"]:
        m = re.search(r"uptime is\s+(.+)$", version_text, re.IGNORECASE | re.MULTILINE)
        if m:
            identity["uptime"] = m.group(1).strip()

    # SoftWare Version / product version lines.
    # Switches (e.g. S5720) often have a useful product SoftWare line with VRP/VxxxR.
    # USG firewall MPUs may emit board-level "Software Version : Version 5.160 RELEASE ..."
    # which is less informative than the VRP product line already captured above — skip those.
    m = re.search(
        r"(?:SoftWare|Software)\s+Version\s*[:：]\s*(.+)$",
        version_text,
        re.IGNORECASE | re.MULTILINE,
    )
    if m:
        sw = m.group(1).strip()
        if (
            re.search(r"VRP|V\d{3}R", sw, re.IGNORECASE)
            or not identity["software_version"]
        ):
            identity["software_version"] = sw

    # display esn examples:
    #   ESN of chassis 1: N023C1009567
    #   ESN of master: xxxx
    esns: list[str] = []
    for pattern in (
        r"ESN\s+of\s+[^:：\r\n]+[:：]\s*(\S+)",
        r"ESN\s*[:：]\s*(\S+)",
        r"Bar\s*code\s*[:：]\s*(\S+)",
        r"Serial\s*Number\s*[:：]\s*(\S+)",
    ):
        for found in re.findall(pattern, esn_text, re.IGNORECASE):
            if found and found not in esns:
                esns.append(found)

    # Also try version text for ESN
    for found in re.findall(r"ESN\s*[:：]\s*(\S+)", version_text, re.IGNORECASE):
        if found and found not in esns:
            esns.append(found)

    identity["esns"] = esns
    if esns:
        identity["serial_number"] = esns[0]

    return identity


def _parse_cpu(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "system_cpu_usage_percent": None,
        "details": [],
        "raw_summary": None,
    }
    # Common: "CPU usage: 5% ..." or "System cpu use rate is : 3%"
    patterns = [
        r"System\s+cpu\s+use\s+rate\s+is\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%",
        r"CPU\s+usage\s*(?:in\s+\d+\s+seconds)?\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        r"CPU\s+Using Percentage\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        r"CpuUtil\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
    ]
    
    max_val = -1.0
    best_raw = None
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            val = float(m.group(1))
            if val > max_val:
                max_val = val
                best_raw = m.group(0).strip()
    
    if max_val >= 0:
        result["system_cpu_usage_percent"] = max_val
        result["raw_summary"] = best_raw

    # Per-slot / per-CPU lines (best effort)
    for m in re.finditer(
        r"(?:CPU|Slot|MPU)\s*[^\r\n]{0,40}?(\d+(?:\.\d+)?)\s*%",
        text,
        re.IGNORECASE,
    ):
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
    }
    patterns = [
        # "Memory Using Percentage Is: 14%"
        r"Memory\s+Using\s+Percentage\s*(?:Is\s*)?[:：]\s*(\d+(?:\.\d+)?)\s*%",
        r"System\s+memory\s+use\s+rate\s+is\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%",
        r"Memory\s+usage\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
        r"UsedRate\s*[:：]\s*(\d+(?:\.\d+)?)\s*%",
    ]
    max_val = -1.0
    best_raw = None
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            val = float(m.group(1))
            if val > max_val:
                max_val = val
                best_raw = m.group(0).strip()
                
    if max_val >= 0:
        result["memory_using_percent"] = max_val
        result["raw_summary"] = best_raw

    # Total/Used/Free — S12700 style:
    #   System Total Memory Is: 2470445056 bytes
    #   Total Memory Used Is: 356011096 bytes
    for key, pat in (
        ("total", r"System\s+Total\s+Memory\s+Is\s*[:：]\s*(\d+\s*\w*)"),
        ("used", r"Total\s+Memory\s+Used\s+Is\s*[:：]\s*(\d+\s*\w*)"),
        ("total_alt", r"Total\s+Memory\s*[:：]\s*(\d+\s*\w+)"),
        ("used_alt", r"Used\s+Memory\s*[:：]\s*(\d+\s*\w+)"),
        ("free", r"Free\s+Memory\s*[:：]\s*(\d+\s*\w+)"),
    ):
        m = re.search(pat, text, re.IGNORECASE)
        if not m:
            continue
        value = m.group(1).strip()
        if key in ("total", "total_alt") and result["total"] is None:
            result["total"] = value
        elif key in ("used", "used_alt") and result["used"] is None:
            result["used"] = value
        elif key == "free":
            result["free"] = value

    return result


def _brief_error_cell(parts: list[str], index: int) -> int | None:
    if index >= len(parts):
        return None
    token = parts[index]
    if re.fullmatch(r"-?\d+", token):
        return int(token)
    return None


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
    if not text.strip():
        return result

    lines = text.splitlines()
    # Skip header lines until we see interface-like rows.
    # inErrors/outErrors are summed only when that header names the columns.
    data_lines: list[str] = []
    started = False
    err_in_idx: int | None = None
    err_out_idx: int | None = None
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Header indicators
        if re.search(r"Interface\s+.*PHY|^Interface\b", stripped, re.IGNORECASE):
            header = [part.lower() for part in stripped.split()]
            if "inerrors" in header and "outerrors" in header:
                err_in_idx = header.index("inerrors")
                err_out_idx = header.index("outerrors")
            started = True
            continue
        if re.match(r"^(InUti|OutUti|Legend|Note|\*)", stripped, re.IGNORECASE):
            continue
        # Include common switch + firewall interface names (USG: Aux, Virtual-if, 40GE, …)
        if started or re.match(
            r"^(GE|GigabitEthernet|XGE|10GE|25GE|40GE|100GE|Eth-Trunk|"
            r"MEth|Vlanif|LoopBack|NULL|Stack-Port|Ethernet|Aux|"
            r"Virtual-if|Virtual-Template|Tunnel|Cellular)",
            stripped,
            re.IGNORECASE,
        ):
            started = True
            data_lines.append(stripped)

    up = down = admin_down = other = 0
    err_in_sum = 0
    err_out_sum = 0
    err_found = err_in_idx is not None and err_out_idx is not None
    sample: list[dict[str, Any]] = []

    for line in data_lines:
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        # Heuristic: PHY / protocol status often columns 1-2 after name
        # e.g. "GE1/0/1  up  up  ..." or "GE1/0/1  *down  down ..."
        phy = parts[1].lower() if len(parts) > 1 else ""
        protocol = parts[2].lower() if len(parts) > 2 else ""

        status_tokens = {phy.replace("*", ""), protocol.replace("*", "")}
        if "up" in status_tokens and "down" not in status_tokens:
            up += 1
            state = "up"
        elif "*down" in phy or phy == "*down" or "administratively" in line.lower():
            admin_down += 1
            state = "admin_down"
        elif "down" in status_tokens:
            down += 1
            state = "down"
        else:
            other += 1
            state = "other"

        if (
            err_found
            and err_in_idx is not None
            and err_out_idx is not None
            and not name.lower().startswith("eth-trunk")
        ):
            err_in = _brief_error_cell(parts, err_in_idx)
            err_out = _brief_error_cell(parts, err_out_idx)
            if err_in is not None:
                err_in_sum += err_in
            if err_out is not None:
                err_out_sum += err_out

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
            "error_in_sum": err_in_sum if err_found else None,
            "error_out_sum": err_out_sum if err_found else None,
            "interfaces_sample": sample,
        }
    )
    return result
