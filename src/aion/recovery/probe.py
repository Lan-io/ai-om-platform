"""Office-network probe rules for the recovery coordinator.

A missing file, ``approved`` other than true, or an empty target list refuses
recovery before any stage starts. This module does not name a gateway, a
device, or a DNS name. Targets come only from the operator's config file.
"""

from __future__ import annotations

import math
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import yaml

ProbeFn = Callable[[str, int, float], bool]


@dataclass(frozen=True)
class ProbeTarget:
    host: str
    port: int


@dataclass(frozen=True)
class ProbeRules:
    approved: bool
    targets: tuple[ProbeTarget, ...]
    timeout_seconds: float
    allow_fallback: bool
    source: str
    error: str = ""

    @property
    def configured(self) -> bool:
        return self.approved and bool(self.targets) and not self.error


@dataclass(frozen=True)
class ProbeResult:
    ok: bool
    reason: str


def load_rules(path: Path) -> ProbeRules:
    """Read probe rules. A missing file is unapproved, not an invented target."""
    source = str(path)
    if not path.is_file():
        return ProbeRules(False, (), 2.0, False, source, "")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return ProbeRules(False, (), 2.0, False, source, f"unreadable:{exc.__class__.__name__}")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        return ProbeRules(False, (), 2.0, False, source, "not_a_mapping")
    approved = raw.get("approved") is True
    allow_fallback = raw.get("allow_fallback") is True
    timeout = raw.get("timeout_seconds", 2)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        return ProbeRules(False, (), 2.0, False, source, "timeout_seconds")
    # LAN-172: nan passed both comparisons and later crashed the probe.
    if not math.isfinite(timeout) or timeout <= 0 or timeout > 30:
        return ProbeRules(False, (), 2.0, False, source, "timeout_seconds")
    targets, error = _targets(raw.get("targets"))
    if error:
        return ProbeRules(False, (), float(timeout), allow_fallback, source, error)
    return ProbeRules(approved, targets, float(timeout), allow_fallback, source, "")


def evaluate(rules: ProbeRules, probe: ProbeFn) -> ProbeResult:
    """Fail closed. ``probe`` is not called unless the rules are approved."""
    if rules.error:
        return ProbeResult(False, f"probe_config_invalid:{rules.error}")
    if not rules.approved or not rules.targets:
        return ProbeResult(False, "probe_unconfigured")
    chosen = rules.targets if rules.allow_fallback else rules.targets[:1]
    last = "probe_failed"
    for target in chosen:
        try:
            ok = probe(target.host, target.port, rules.timeout_seconds)
        except (OSError, ValueError):  # ValueError: e.g. UnicodeError for a label over 63 chars
            ok = False
        if ok:
            return ProbeResult(True, "probe_ok")
        last = "probe_failed"
    return ProbeResult(False, last)


def tcp_probe(host: str, port: int, timeout: float) -> bool:
    """One TCP connect. Used only after an approved rule selects ``host``."""
    with socket.create_connection((host, port), timeout=timeout):
        return True


def _targets(raw: Any) -> tuple[tuple[ProbeTarget, ...], str]:
    if raw is None:
        return (), ""
    if not isinstance(raw, list):
        return (), "targets"
    found: list[ProbeTarget] = []
    for item in raw:
        if not isinstance(item, dict):
            return (), "target"
        host = item.get("host")
        port = item.get("port")
        if not isinstance(host, str) or not host.strip() or len(host.strip()) > 253:
            return (), "target_host"
        if isinstance(port, bool) or not isinstance(port, int):
            return (), "target_port"
        if port < 1 or port > 65535:
            return (), "target_port"
        found.append(ProbeTarget(host.strip(), port))
    return tuple(found), ""
