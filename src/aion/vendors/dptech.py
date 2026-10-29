"""DPtech Conplat plugin — LSW vs ADX is by device_type, never hostname/IP."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from aion.parsers.dptech_basic import parse_dptech_basic
from aion.parsers.dptech_standard import parse_dptech_standard
from aion.profiles.basic import (
    CollectCommand,
    _DPTECH_BASIC,
    _DPTECH_SWITCH_INTERFACE_STATUS,
)
from aion.profiles.standard import _DPTECH_ADX_STANDARD, _DPTECH_LSW_STANDARD
from aion.vendors.plugin import basic_not_implemented_message, default_skip_reason

_STANDARD_TYPES = frozenset({"switch", "loadbalancer"})


class DPtechPlugin:
    vendor = "DPtech"

    def supports(self, profile: str, device_type: str | None = None) -> bool:
        if profile == "basic":
            return True
        if profile == "standard":
            return (device_type or "").strip().lower() in _STANDARD_TYPES
        return False

    def commands(
        self, profile: str, device_type: str | None = None
    ) -> list[CollectCommand]:
        dtype = (device_type or "").strip().lower()
        if profile == "basic":
            cmds = list(_DPTECH_BASIC)
            if dtype == "switch":
                # Insert before running-config so config stays last.
                cmds.insert(-1, _DPTECH_SWITCH_INTERFACE_STATUS)
            return cmds
        if profile == "standard":
            if dtype == "switch":
                return list(_DPTECH_LSW_STANDARD)
            if dtype == "loadbalancer":
                return list(_DPTECH_ADX_STANDARD)
            raise ValueError(self.not_implemented_message(profile, device_type))
        raise ValueError(self.not_implemented_message(profile, device_type))

    def plumbed_sections(self) -> dict[str, tuple[str, ...]]:
        """DPtech does not rename logical command names."""
        return {}

    def parse(
        self,
        profile: str,
        raw_outputs: dict[str, str],
        model: str | None = None,
        software: str | None = None,
        *,
        commands: Sequence[CollectCommand] | None = None,
    ) -> dict[str, Any]:
        # No DPtech series chain is registered. The arguments are accepted so
        # collect can pass the inventory model, recorded software, and planned
        # command table to every plugin. This plugin does not read them.
        _ = model, software, commands
        if profile == "basic":
            return parse_dptech_basic(raw_outputs)
        if profile == "standard":
            return parse_dptech_standard(raw_outputs)
        return {}

    def skip_reason(self, profile: str, device_type: str | None = None) -> str | None:
        if self.supports(profile, device_type):
            return None
        if profile == "standard":
            return (
                f"standard profile not implemented for vendor='DPtech' "
                f"device_type={device_type!r}"
            )
        return default_skip_reason(self.vendor, profile, device_type)

    def not_implemented_message(
        self, profile: str, device_type: str | None = None
    ) -> str:
        if profile == "basic":
            return basic_not_implemented_message(self.vendor)
        if profile == "standard":
            return (
                f"Standard profile not implemented for vendor='DPtech' "
                f"device_type={device_type!r} (supported: switch, loadbalancer)."
            )
        return (
            f"Standard profile not implemented for vendor={self.vendor!r} "
            f"(supported: Huawei, H3C, DPtech switch/loadbalancer)."
        )
