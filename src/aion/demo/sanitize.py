"""Build a sanitized demo data root from real field data (LAN-155).

Reads only what the cockpit reads: ``data/<day>/**/*.json``, ``reports/<day>/analysis.json``,
``reports/<day>/daily_inspection.html`` and the inventory. Never reads ``raw/``, ``backups/``,
``config/`` or SSH keys. Writes a new data root with the same layout, rebuilds its cockpit
index, scans every written byte for the original identifiers and only then writes
``DEMO_MANIFEST.json``. A leak removes the output and exits 3.

What is replaced: hostnames / sysnames, sites, management and every other IPv4 / IPv6,
MAC addresses, serial numbers / ESNs, inventory accounts, ``user=`` style accounts in log
text, local paths. Interface descriptions and inventory notes are blanked. SSH fields and
``*_path`` / ``*_dir`` keys are dropped. Measurements, statuses, risks, dates and models
are kept as recorded, so the demo shows real results, only de-identified.

The replacement map is keyed by a random salt per run and is never written anywhere.

``--rerender-reports`` (LAN-158) renders each day's ``daily_inspection.html`` from its sanitized
``analysis.json`` with the current report template (then sanitizes the page again), so old days
show the current report design. A day whose analysis no longer fits the renderer keeps the
sanitized original HTML and is listed as a ``[warn]`` line. The source ``reports/`` is never written.

Usage::

    python scripts/build_demo_dataset.py --out D:\\aion-demo [--source ROOT] [--days 30 | --all-days] [--rerender-reports]

Exit codes: 0 written and verified / 2 bad arguments / 3 leak found (output removed).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import hmac
import ipaddress
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from aion.analysis.backup_continuity import redact_change_summary
from aion.demo import DEMO_MANIFEST

_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Keys removed outright (credentials, local paths, free-text notes).
_DROP_KEYS = frozenset(
    {"ssh_key", "username", "auth_method", "ssh_port", "password", "secret", "community", "notes"}
)
# Keys whose string value is blanked (often carries peer names or locations).
_BLANK_KEYS = frozenset({"description", "desc", "remark", "location", "contact", "alias"})
_SERIAL_KEY = re.compile(r"(serial|(^|_)esns?($|_)|(^|_)sn($|_)|bar_?code)", re.I)
_HOST_KEYS = frozenset({"hostname", "sysname", "device_name"})
# Inventory keys published in the demo; everything else is dropped.
_INVENTORY_KEYS = (
    "id",
    "hostname",
    "management_ip",
    "vendor",
    "model",
    "device_type",
    "role",
    "site",
    "enabled",
    "tags",
    "last_verified",
)
_ROLE_CODE = {
    "core": "CORE",
    "aggregation": "AGG",
    "access": "ACC",
    "border": "EDGE",
    "edge": "EDGE",
    "firewall": "FW",
    "mgmt": "MGMT",
    "management": "MGMT",
    "wireless": "WLAN",
}

_WIN_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:\\[^\s\"'<>|,;]*")
_UNC_PATH = re.compile(r"\\\\[A-Za-z0-9._$-]+\\[^\s\"'<>|,;]*")
_MAC_DASH = re.compile(r"(?<![0-9A-Fa-f-])[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}(?![0-9A-Fa-f-])")
_MAC_DOT = re.compile(r"(?<![0-9A-Fa-f.])[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}(?![0-9A-Fa-f.])")
_MAC_PAIRS = re.compile(
    r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"
)
_IPV6_CANDIDATE = re.compile(r"(?<![0-9A-Fa-f:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![0-9A-Fa-f:])")
_IPV4 = re.compile(
    r"(?<!\d)(?<!\d\.)((?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3})(?!\d|\.\d)"
)
# The value must end at a delimiter and must not itself be a key ("LOGIN: User=x").
_ACCOUNT_KV = re.compile(
    r"(?i)\b(user(?:\s*name)?|username|account|login(?:\s*name)?)(\s*[=:]\s*)"
    r"([^\s,;'\"()\[\]=:]{1,64})(?![^\s,;'\"()\[\]=:]|[=:])"
)
# Login names in device log phrasing (LAN-156). Group 1 is the account.
#   SSHS_CONNECT: SSH user alice (IP: ...)      SSHS_LOG: User alice logged out from ...
#   WEB_AGENT_TIMEOUT: user alice from ...      SHELL_CMD: -User=alice-IPAddr=...
#   sshd: Change of username or service not allowed: (alice,ssh-connection)
_LOG_ACCOUNTS = (
    re.compile(r"(?i)\b(?:ssh|sftp|scp|telnet|ftp|https?|web|netconf|console)\s+user\s+([^\s(),;:=]{1,64})(?=\s*\()"),
    re.compile(
        r"(?i)\buser\s+([^\s(),;:=]{1,64})"
        r"(?=\s+(?:logged|login|logout|log\s+(?:in|out)|from|failed|succeeded|connected|disconnected)\b)"
    ),
    re.compile(r"(?i)\buser(?:\s*name)?=([^\s,;'\"()\[\]=:*-]{1,64})(?=-[A-Za-z][A-Za-z0-9]*=)"),
    re.compile(r"(?i)\busername\b[^()\n]{0,40}\(([^\s,()=:]{1,64}),"),
)
# Placeholders the sanitizer itself writes; never treated as a real account.
_ACCOUNT_PLACEHOLDERS = frozenset({"operator", "*", "**", "***"})
# Owner notice in report footers ("© <organisation> ... 联系电话：...") names the real site (LAN-156).
_OWNER_NOTICE = re.compile(r"(?:©|&copy;)[^<\r\n]*")
DEMO_OWNER_NOTICE = "© 夜巡 演示环境 · 脱敏数据"
_PHONE_CTX = re.compile(r"(?i)((?:电话|手机|联系方式|tel|phone|mobile)\s*[:：]?\s*)(\+?\d[\d -]{5,18}\d)")
_SERIAL_KV = re.compile(
    r"(?i)\b(serial(?:[ _-]?(?:number|no))?|esn|sn|bar[ _-]?code)(\s*[:=]\s*)([A-Za-z0-9][A-Za-z0-9-]{5,})"
)
_DEMO_NET_V4 = ipaddress.ip_network("198.18.0.0/15")


class SanitizeError(Exception):
    pass


@dataclass
class Plan:
    salt: bytes
    device_host: dict[str, str] = field(default_factory=dict)
    host_map: dict[str, str] = field(default_factory=dict)  # lower(original) -> pseudonym
    site_map: dict[str, str] = field(default_factory=dict)
    mgmt_ip: dict[str, str] = field(default_factory=dict)
    usernames: set[str] = field(default_factory=set)
    serial_map: dict[str, str] = field(default_factory=dict)
    ip_map: dict[str, str] = field(default_factory=dict)
    ip6_map: dict[str, str] = field(default_factory=dict)
    mac_map: dict[str, str] = field(default_factory=dict)
    used_ips: set[str] = field(default_factory=set)
    # Pseudonyms already handed out (normalized), so they map to themselves.
    _pseudo_serials: set[str] = field(default_factory=set)
    _pseudo_ip6: set[str] = field(default_factory=set)
    _pseudo_macs: set[str] = field(default_factory=set)
    _host_re: re.Pattern[str] | None = None
    _serial_re: re.Pattern[str] | None = None
    _site_res: list[tuple[re.Pattern[str], str]] = field(default_factory=list)
    _user_re: re.Pattern[str] | None = None

    def digest(self, kind: str, value: str, size: int = 12) -> str:
        mac = hmac.new(self.salt, f"{kind}:{value}".encode("utf-8"), hashlib.sha256)
        return mac.hexdigest()[:size]

    def compile(self) -> None:
        hosts = sorted(self.host_map, key=len, reverse=True)
        self._host_re = (
            re.compile(
                r"(?<![A-Za-z0-9])(" + "|".join(re.escape(h) for h in hosts) + r")(?![A-Za-z0-9])",
                re.I,
            )
            if hosts
            else None
        )
        serials = sorted(self.serial_map, key=len, reverse=True)
        self._serial_re = (
            re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(s) for s in serials) + r")(?![A-Za-z0-9])")
            if serials
            else None
        )
        self._site_res = []
        for site, alias in sorted(self.site_map.items(), key=lambda kv: len(kv[0]), reverse=True):
            flags = re.I if len(site) >= 4 else 0
            self._site_res.append(
                (re.compile(r"(?<![A-Za-z0-9])" + re.escape(site) + r"(?![A-Za-z0-9])", flags), alias)
            )
        users = sorted(self.usernames, key=len, reverse=True)
        self._user_re = (
            re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(u) for u in users) + r")(?![A-Za-z0-9_])", re.I)
            if users
            else None
        )

    # ------------------------------------------------------------ pseudonyms

    # A pseudonym maps to itself, so a second sanitize_text pass over already-sanitized text
    # (LAN-158 re-rendered reports) neither re-maps nor "learns" demo values as originals.

    def serial(self, value: str) -> str:
        got = self.serial_map.get(value)
        if got is None and value in self._pseudo_serials:
            return value
        if got is None:
            got = "DEMO" + self.digest("sn", value, 16).upper()
            self.serial_map[value] = got
            self._pseudo_serials.add(got)
        return got

    def ipv4(self, value: str) -> str:
        if _keep_ipv4(value) or value in self.used_ips:
            return value
        got = self.ip_map.get(value)
        if got is not None:
            return got
        seed = int(self.digest("ip4", value, 8), 16)
        for step in range(65536):
            n = (seed + step) % 65536
            candidate = f"198.19.{n // 256}.{n % 256}"
            if n % 256 in (0, 255) or candidate in self.used_ips:
                continue
            break
        else:  # pragma: no cover - 65k distinct addresses in one dataset
            raise SanitizeError("ran out of demo IPv4 addresses")
        self.used_ips.add(candidate)
        self.ip_map[value] = candidate
        return candidate

    def ipv6(self, value: str) -> str:
        got = self.ip6_map.get(value)
        if got is None and value.lower() in self._pseudo_ip6:
            return value
        if got is None:
            h = self.digest("ip6", value, 8)
            got = f"2001:db8::{h[:4]}:{h[4:]}"
            self.ip6_map[value] = got
            self._pseudo_ip6.add(got.lower())
        return got

    def mac(self, value: str, style: str) -> str:
        key = re.sub(r"[^0-9a-f]", "", value.lower())
        if value not in self.mac_map and key in self._pseudo_macs:
            return value
        h = "02" + self.digest("mac", key, 10)
        self._pseudo_macs.add(h)
        if style == "dash":
            out = f"{h[0:4]}-{h[4:8]}-{h[8:12]}"
        elif style == "dot":
            out = f"{h[0:4]}.{h[4:8]}.{h[8:12]}"
        else:
            out = style.join(h[i : i + 2] for i in range(0, 12, 2))
        if value.isupper():
            out = out.upper()
        self.mac_map[value] = out
        return out

    def host(self, original: str, device_id: str | None) -> str:
        key = original.lower()
        got = self.host_map.get(key)
        if got is not None:
            return got
        got = self.device_host.get(device_id or "") or f"HOST-{self.digest('host', key, 6).upper()}"
        self._register_host(original, got)
        return got

    def _register_host(self, original: str, pseudo: str) -> None:
        for variant in _host_variants(original):
            self.host_map.setdefault(variant.lower(), pseudo)
        self._host_re = None


def _host_variants(name: str) -> list[str]:
    out = [name]
    stripped = re.sub(r"[-_](stack|STACK|Stack)$", "", name)
    if stripped != name and len(stripped) >= 6:
        out.append(stripped)
    return out


def _keep_ipv4(value: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError:
        return True
    n = int(addr)
    if addr.is_loopback or n == 0:
        return True
    ones = bin(n)[2:].zfill(32)
    # netmask (1…10…0) or wildcard mask (0…01…1)
    return "01" not in ones or "10" not in ones


# ----------------------------------------------------------------- text / json


def sanitize_text(text: str, plan: Plan) -> str:
    if not text:
        return text
    if plan._host_re is None and plan.host_map:
        plan.compile()
    out = _UNC_PATH.sub("<path>", text)
    out = _WIN_PATH.sub("<path>", out)
    out = _MAC_DASH.sub(lambda m: plan.mac(m.group(0), "dash"), out)
    out = _MAC_DOT.sub(lambda m: plan.mac(m.group(0), "dot"), out)
    out = _MAC_PAIRS.sub(lambda m: plan.mac(m.group(0), m.group(1)), out)
    out = _IPV6_CANDIDATE.sub(lambda m: _ipv6_sub(m.group(0), plan), out)
    out = _IPV4.sub(lambda m: plan.ipv4(m.group(1)), out)
    out = _SERIAL_KV.sub(lambda m: m.group(1) + m.group(2) + plan.serial(m.group(3)), out)
    if plan._serial_re is not None:
        out = plan._serial_re.sub(lambda m: plan.serial(m.group(1)), out)
    if plan._host_re is not None:
        out = plan._host_re.sub(lambda m: plan.host_map[m.group(1).lower()], out)
    for pattern, alias in plan._site_res:
        out = pattern.sub(alias, out)
    if plan._user_re is not None:
        out = plan._user_re.sub("operator", out)
    out = _ACCOUNT_KV.sub(lambda m: m.group(1) + m.group(2) + "***", out)
    for pattern in _LOG_ACCOUNTS:
        out = pattern.sub(_mask_account, out)
    out = _OWNER_NOTICE.sub(DEMO_OWNER_NOTICE, out)
    out = _PHONE_CTX.sub(lambda m: m.group(1) + "***", out)
    # backup_change_summary snippets written before snippet redaction may hold a
    # plaintext community / password line (analysis.json, cockpit deck, report HTML).
    out = redact_change_summary(out)
    return out


def _mask_account(m: re.Match[str]) -> str:
    whole = m.group(0)
    start, end = m.start(1) - m.start(0), m.end(1) - m.start(0)
    value = m.group(1)
    masked = value if value.lower() in _ACCOUNT_PLACEHOLDERS else "operator"
    return whole[:start] + masked + whole[end:]


def log_accounts(text: str) -> set[str]:
    """Login names that device log phrasing reveals in ``text`` (placeholders excluded)."""
    found: set[str] = set()
    for pattern in _LOG_ACCOUNTS:
        for m in pattern.finditer(text):
            value = m.group(1)
            if value.lower() not in _ACCOUNT_PLACEHOLDERS:
                found.add(value)
    return found


def _learn_accounts(text: str, plan: Plan) -> None:
    # Numeric or very short names are masked in context only: as a global token they
    # would also rewrite counters and other measurements ("user 11295" vs "11295 pkts").
    for name in log_accounts(text):
        if len(name) >= 3 and not name.isdigit():
            plan.usernames.add(name)


def _ipv6_sub(token: str, plan: Plan) -> str:
    if "::" not in token and token.count(":") < 7:
        return token
    try:
        addr = ipaddress.IPv6Address(token)
    except ValueError:
        return token
    if addr.is_loopback or addr.is_unspecified:
        return token
    return plan.ipv6(token)


def sanitize_json(obj: Any, plan: Plan, device_id: str | None = None) -> Any:
    if isinstance(obj, dict):
        own_id = obj.get("device_id") if isinstance(obj.get("device_id"), str) else device_id
        out: dict[str, Any] = {}
        for key, value in obj.items():
            k = str(key)
            lower = k.lower()
            if lower in _DROP_KEYS or lower.endswith("_path") or lower.endswith("_dir"):
                continue
            if lower in _BLANK_KEYS and isinstance(value, str):
                out[sanitize_text(k, plan)] = ""
                continue
            if lower in _HOST_KEYS and isinstance(value, str) and value:
                out[k] = plan.host(value, own_id)
                continue
            if _SERIAL_KEY.search(lower):
                out[k] = _serial_value(value, plan)
                continue
            out[sanitize_text(k, plan)] = sanitize_json(value, plan, own_id)
        return out
    if isinstance(obj, list):
        return [sanitize_json(item, plan, device_id) for item in obj]
    if isinstance(obj, str):
        return sanitize_text(obj, plan)
    return obj


def _serial_value(value: Any, plan: Plan) -> Any:
    if isinstance(value, str):
        return plan.serial(value) if value.strip() else value
    if isinstance(value, list):
        return [_serial_value(v, plan) for v in value]
    if isinstance(value, dict):
        return {k: _serial_value(v, plan) for k, v in value.items()}
    return value


def _collect(obj: Any, plan: Plan, device_id: str | None) -> None:
    """First pass: learn hostnames and serials so free text can be rewritten too."""
    if isinstance(obj, dict):
        own_id = obj.get("device_id") if isinstance(obj.get("device_id"), str) else device_id
        for key, value in obj.items():
            lower = str(key).lower()
            if lower in _HOST_KEYS and isinstance(value, str) and value.strip():
                plan.host(value.strip(), own_id)
            elif _SERIAL_KEY.search(lower):
                for item in _flatten_strings(value):
                    if len(item.strip()) >= 6:
                        plan.serial(item.strip())
            else:
                _collect(value, plan, own_id)
    elif isinstance(obj, list):
        for item in obj:
            _collect(item, plan, device_id)
    elif isinstance(obj, str):
        _learn_accounts(obj, plan)


def _flatten_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for v in value for s in _flatten_strings(v)]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _flatten_strings(v)]
    return []


# --------------------------------------------------------------------- plan


def build_plan(inventory: list[dict[str, Any]], salt: bytes) -> Plan:
    plan = Plan(salt=salt)
    sites = sorted({str(r.get("site")) for r in inventory if r.get("site")})
    for i, site in enumerate(sites):
        plan.site_map[site] = f"SITE-{chr(ord('A') + i) if i < 26 else i}"
    counters: dict[str, int] = {}
    site_index = {site: i for i, site in enumerate(sites)}
    for row in sorted(inventory, key=lambda r: str(r.get("id", ""))):
        device_id = str(row.get("id") or "")
        if not device_id:
            continue
        role = str(row.get("role") or row.get("device_type") or "node").lower()
        code = _ROLE_CODE.get(role, re.sub(r"[^A-Z0-9]", "", role.upper())[:5] or "NODE")
        counters[code] = counters.get(code, 0) + 1
        site = plan.site_map.get(str(row.get("site") or ""), "SITE-X")
        model = re.sub(r"[^A-Za-z0-9-]", "", str(row.get("model") or ""))[:14].strip("-")
        parts = [site, code] + ([model] if model else []) + [f"{counters[code]:02d}"]
        pseudo = "-".join(parts)
        plan.device_host[device_id] = pseudo
        hostname = str(row.get("hostname") or "").strip()
        if hostname:
            plan._register_host(hostname, pseudo)
        ip = str(row.get("management_ip") or "").strip()
        if ip and not _keep_ipv4(ip):
            seq = len(plan.mgmt_ip) + 1
            if seq > 254:
                # The last octet would stop being a valid address.
                raise SanitizeError("more than 254 management addresses; extend the demo address plan")
            pseudo_ip = f"198.18.{site_index.get(str(row.get('site') or ''), 9) + 10}.{seq}"
            plan.mgmt_ip[ip] = pseudo_ip
            plan.ip_map[ip] = pseudo_ip
            plan.used_ips.add(pseudo_ip)
        user = str(row.get("username") or "").strip()
        if len(user) >= 3:
            plan.usernames.add(user)
    return plan


def sanitize_inventory(rows: list[dict[str, Any]], plan: Plan) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        device_id = str(row.get("id") or "")
        if not device_id:
            continue
        item: dict[str, Any] = {}
        for key in _INVENTORY_KEYS:
            if key not in row:
                continue
            value = row[key]
            if key == "hostname":
                item[key] = plan.device_host.get(device_id, plan.host(str(value), device_id))
            elif key == "site":
                item[key] = plan.site_map.get(str(value), "SITE-X")
            else:
                item[key] = sanitize_json(value, plan, device_id)
        out.append(item)
    return out


# ------------------------------------------------------------------- build


@dataclass
class BuildReport:
    out: Path
    days: list[str]
    device_count: int
    files_written: int
    leaks: list[str]
    # LAN-158 --rerender-reports: days rendered with the current template, and days that
    # fell back to the sanitized original HTML (day, reason).
    rerendered: list[str] = field(default_factory=lambda: [])
    rerender_fallback: list[tuple[str, str]] = field(default_factory=lambda: [])


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _pick_days(source: Path, days: int | None) -> list[str]:
    found: set[str] = set()
    for base in (source / "data", source / "reports"):
        if base.is_dir():
            found |= {p.name for p in base.iterdir() if p.is_dir() and _DAY_RE.fullmatch(p.name)}
    ordered = sorted(found)
    if days is not None:
        ordered = ordered[-days:] if days > 0 else []
    return ordered


def _check_paths(source: Path, out: Path) -> None:
    src = source.resolve()
    dst = out.resolve()
    if not (src / "data").is_dir():
        raise SanitizeError(f"source has no data/ directory: {src}")
    if dst == src or src in dst.parents and dst.relative_to(src).parts[0] in {
        "data",
        "reports",
        "raw",
        "backups",
        "logs",
        "docs",
        "config",
    }:
        raise SanitizeError("--out must not be the source root or inside its data trees")
    if dst in src.parents:
        raise SanitizeError("--out must not contain the source root")
    if dst.exists() and any(dst.iterdir()):
        raise SanitizeError(f"--out must be a new or empty directory: {dst}")


def build_demo_dataset(
    source: Path,
    out: Path,
    *,
    days: int | None = 30,
    salt: bytes | None = None,
    rebuild_index: bool = True,
    now: datetime | None = None,
    rerender_reports: bool = False,
) -> BuildReport:
    _check_paths(source, out)
    inventory_raw = _load_json(source / "docs" / "device-inventory.json")
    if not isinstance(inventory_raw, list):
        raise SanitizeError("source docs/device-inventory.json is missing or not a list")
    inventory = [row for row in inventory_raw if isinstance(row, dict)]
    plan = build_plan(inventory, salt or os.urandom(16))
    chosen = _pick_days(source, days)

    # Pass 1: learn hostnames and serials from every file we will publish.
    sources: list[tuple[Path, Path, str | None]] = []
    for day in chosen:
        day_dir = source / "data" / day
        if day_dir.is_dir():
            for path in sorted(day_dir.rglob("*.json")):
                rel = path.relative_to(source)
                device_id = path.parent.name if path.parent != day_dir else None
                sources.append((path, rel, device_id))
        analysis = source / "reports" / day / "analysis.json"
        if analysis.is_file():
            sources.append((analysis, analysis.relative_to(source), None))
    loaded: list[tuple[Path, Any, str | None]] = []
    for path, rel, device_id in sources:
        payload = _load_json(path)
        if payload is None:
            continue
        _collect(payload, plan, device_id)
        loaded.append((rel, payload, device_id))
    for day in chosen:
        html = source / "reports" / day / "daily_inspection.html"
        if html.is_file():
            _learn_accounts(html.read_text(encoding="utf-8"), plan)
    plan.compile()

    out.mkdir(parents=True, exist_ok=True)
    written = 0
    rerendered: list[str] = []
    fallback: list[tuple[str, str]] = []
    try:
        _write_json(out / "docs" / "device-inventory.json", sanitize_inventory(inventory, plan))
        written += 1
        sanitized_analysis: dict[str, Any] = {}
        for rel, payload, device_id in loaded:
            clean = sanitize_json(payload, plan, device_id)
            _write_json(out / rel, clean)
            written += 1
            parts = rel.parts
            if len(parts) == 3 and parts[0] == "reports" and parts[2] == "analysis.json":
                sanitized_analysis[parts[1]] = clean
        for day in chosen:
            html = source / "reports" / day / "daily_inspection.html"
            target = out / "reports" / day / "daily_inspection.html"
            if rerender_reports and day in sanitized_analysis:
                rendered, reason = _rerender_report(sanitized_analysis[day], plan)
                if rendered is not None:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(rendered, encoding="utf-8")
                    written += 1
                    rerendered.append(day)
                    continue
                fallback.append((day, reason))
            if html.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(sanitize_text(html.read_text(encoding="utf-8"), plan), encoding="utf-8")
                written += 1
        if rebuild_index:
            from aion.cockpit.cli import main as rebuild_main

            if rebuild_main(["--all-days", "--root", str(out)]) != 0:
                raise SanitizeError("cockpit index rebuild failed for the demo root")
        leaks = scan_for_leaks(out, plan, source)
    except BaseException:
        _wipe(out)
        raise
    if leaks:
        _wipe(out)
        return BuildReport(out=out, days=chosen, device_count=len(inventory), files_written=0, leaks=leaks)
    withheld = [d for d in chosen if (source / "reports" / d / "registration.xlsx").is_file()]
    stamp = (now or datetime.now()).astimezone().isoformat(timespec="seconds")
    _write_json(
        out / DEMO_MANIFEST,
        {
            "dataset": "demo",
            "sanitized": True,
            "generated_at": stamp,
            "first_day": chosen[0] if chosen else None,
            "last_day": chosen[-1] if chosen else None,
            "day_count": len(chosen),
            "device_count": len(inventory),
            # registration.xlsx is binary and not sanitized, so it is never published;
            # these days had one in the field, so the cockpit can say "withheld", not "missing".
            "withheld_exports": {"registration.xlsx": withheld},
            "note": "Field data with identifiers replaced (hostnames, sites, IPs, MACs, serials, accounts, paths). "
            "Measurements and results are as recorded. No collection runs in this deployment.",
        },
    )
    return BuildReport(
        out=out,
        days=chosen,
        device_count=len(inventory),
        files_written=written + 1,
        leaks=[],
        rerendered=rerendered,
        rerender_fallback=fallback,
    )


def _rerender_report(analysis: Any, plan: Plan) -> tuple[str | None, str]:
    """Render a day's report HTML with the current template from its sanitized analysis.

    Returns ``(html, "")`` or ``(None, reason)`` when the analysis does not fit the current
    renderer (older field layout); the caller then publishes the sanitized original HTML.
    The rendered page goes through ``sanitize_text`` again: the template's own footer carries
    the owner notice and contact number.
    """
    if not isinstance(analysis, dict):
        return None, "analysis.json is not an object"
    from aion.report.renderer import render_html

    try:
        html = render_html(copy.deepcopy(cast(dict[str, Any], analysis)))
    except Exception as exc:  # noqa: BLE001 - any template/shape error means "use the original"
        return None, f"{type(exc).__name__}: {exc}"[:200]
    return sanitize_text(html, plan), ""


def _wipe(out: Path) -> None:
    if out.is_dir():
        for child in out.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)


def leak_tokens(plan: Plan, source: Path) -> list[tuple[str, re.Pattern[str]]]:
    """Every original identifier the output must not contain."""
    tokens: list[tuple[str, re.Pattern[str]]] = []

    def add(kind: str, value: str, flags: int = 0) -> None:
        if value:
            tokens.append(
                (f"{kind}:{value}", re.compile(r"(?<![A-Za-z0-9])" + re.escape(value) + r"(?![A-Za-z0-9])", flags))
            )

    for host in plan.host_map:
        add("hostname", host, re.I)
    for site in plan.site_map:
        add("site", site, re.I if len(site) >= 4 else 0)
    for user in plan.usernames:
        add("account", user, re.I)
    for serial in plan.serial_map:
        add("serial", serial)
    for ip in plan.ip_map:
        tokens.append((f"ip:{ip}", re.compile(r"(?<![\d.])" + re.escape(ip) + r"(?!\d|\.\d)")))
    for ip6 in plan.ip6_map:
        add("ipv6", ip6, re.I)
    for mac in plan.mac_map:
        add("mac", mac, re.I)
    add("path", str(source.resolve()), re.I)
    return tokens


def scan_for_leaks(out: Path, plan: Plan, source: Path) -> list[str]:
    tokens = leak_tokens(plan, source)
    leaks: list[str] = []
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        text = path.read_bytes().decode("utf-8", errors="replace")
        rel = path.relative_to(out).as_posix()
        for label, pattern in tokens:
            if pattern.search(text):
                leaks.append(f"{rel}: {label}")
        for m in _IPV4.finditer(text):
            ip = m.group(1)
            if not _keep_ipv4(ip) and ipaddress.IPv4Address(ip) not in _DEMO_NET_V4:
                leaks.append(f"{rel}: ip-outside-demo-range:{ip}")
        if _WIN_PATH.search(text):
            leaks.append(f"{rel}: windows-path")
        if log_accounts(text):
            leaks.append(f"{rel}: account-in-log")
        if any(m.group(0) != DEMO_OWNER_NOTICE for m in _OWNER_NOTICE.finditer(text)):
            leaks.append(f"{rel}: owner-notice")
        if _PHONE_CTX.search(text):
            leaks.append(f"{rel}: phone")
    return leaks


# --------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a sanitized cockpit demo data root.")
    parser.add_argument("--out", type=Path, required=True, help="New or empty directory for the demo data root")
    parser.add_argument("--source", type=Path, default=None, help="Source data root (default: resolved data root)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--days", type=int, default=30, help="Most recent N day folders (default 30)")
    group.add_argument("--all-days", action="store_true", help="Every day folder in the source")
    parser.add_argument("--salt", default=None, help="Hex salt for a reproducible map (default: random)")
    parser.add_argument(
        "--rerender-reports",
        action="store_true",
        help="Render each day's daily_inspection.html from its sanitized analysis.json with the current "
        "template (falls back to the sanitized original HTML when a day's analysis does not fit)",
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    if args.source is None:
        from aion.config import ConfigError, resolve_data_root

        try:
            source = resolve_data_root()
        except ConfigError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
    else:
        source = args.source
    try:
        salt = bytes.fromhex(args.salt) if args.salt else None
    except ValueError:
        print("[error] --salt must be hex", file=sys.stderr)
        return 2
    if args.days is not None and args.days < 1 and not args.all_days:
        print("[error] --days must be >= 1", file=sys.stderr)
        return 2
    try:
        report = build_demo_dataset(
            source,
            args.out,
            days=None if args.all_days else args.days,
            salt=salt,
            rerender_reports=args.rerender_reports,
        )
    except SanitizeError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    if report.leaks:
        print(f"[error] {len(report.leaks)} identifier(s) survived sanitizing; output removed:", file=sys.stderr)
        for line in report.leaks[:40]:
            print(f"  {line}", file=sys.stderr)
        return 3
    span = f"{report.days[0]} → {report.days[-1]}" if report.days else "no days"
    print(f"[ok] demo root {report.out} · {len(report.days)} day(s) {span} · {report.device_count} device(s)")
    print(f"[ok] {report.files_written} file(s) written, cockpit index rebuilt, leak scan clean")
    if args.rerender_reports:
        print(f"[ok] {len(report.rerendered)} report(s) rendered with the current template")
        for day, reason in report.rerender_fallback:
            print(f"[warn] {day}: kept the sanitized original report HTML ({reason})")
    print("[ok] serve with AION_DATA_ROOT pointing here; see docs/ops-cloud-demo.md")
    return 0
