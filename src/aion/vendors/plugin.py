"""Vendor plugin protocol and in-process registry (R1).

Collect and profile facades look up plugins here. Command tables stay in
``aion.profiles``; parsers stay in ``aion.parsers``. No hostname/IP dispatch.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable

from aion.profiles.basic import CollectCommand


@runtime_checkable
class VendorPlugin(Protocol):
    """One inventory ``vendor`` value: supports / commands / parse."""

    vendor: str

    def supports(self, profile: str, device_type: str | None = None) -> bool:
        """True when this plugin can collect ``profile`` for ``device_type``."""
        ...

    def commands(
        self, profile: str, device_type: str | None = None
    ) -> list[CollectCommand]:
        """Return the command table for ``profile`` (copy; do not mutate shared lists)."""
        ...

    def plumbed_sections(self) -> dict[str, tuple[str, ...]]:
        """Owner of the rename allowlist.

        A vendor that does not support renames returns an empty dict.
        """
        ...

    def parse(
        self,
        profile: str,
        raw_outputs: dict[str, str],
        model: str | None = None,
        software: str | None = None,
        *,
        commands: Sequence[CollectCommand] | None = None,
    ) -> dict[str, Any]:
        """Parse collected raw outputs for ``profile``.

        ``model`` is the inventory model. ``software`` is the same-day basic
        identity version when standard collect has one. Unknown or omitted
        values keep the generic parse.

        ``commands`` is the command table planned for this run, not the
        execution result. A plugin that does not use the argument ignores it.
        ``None`` means the caller did not pass a table.
        """
        ...

    def skip_reason(self, profile: str, device_type: str | None = None) -> str | None:
        """Batch skip message when unsupported, else None."""
        ...

    def not_implemented_message(
        self, profile: str, device_type: str | None = None
    ) -> str:
        """ValueError text for single-device collect (CLI exit 2)."""
        ...


class PluginRegistry:
    """Name → plugin. Registration is explicit (one line per vendor in ``vendors``)."""

    def __init__(self) -> None:
        self._plugins: dict[str, VendorPlugin] = {}

    def register(self, plugin: VendorPlugin) -> VendorPlugin:
        vendor = plugin.vendor
        if vendor in self._plugins:
            raise ValueError(f"duplicate vendor plugin for {vendor!r}")
        self._plugins[vendor] = plugin
        return plugin

    def get(self, vendor: str) -> VendorPlugin | None:
        return self._plugins.get(vendor)

    def names(self) -> tuple[str, ...]:
        return tuple(self._plugins.keys())

    def all_plugins(self) -> tuple[VendorPlugin, ...]:
        return tuple(self._plugins.values())


def basic_not_implemented_message(vendor: str) -> str:
    return (
        f"Basic profile not implemented for vendor={vendor!r} in stage 1 "
        f"(supported: Huawei, H3C, DPtech)."
    )


def standard_not_implemented_message(vendor: str) -> str:
    return (
        f"Standard profile not implemented for vendor={vendor!r} "
        f"(supported: Huawei, H3C, DPtech switch/loadbalancer)."
    )


def default_skip_reason(
    vendor: str, profile: str, device_type: str | None = None
) -> str:
    _ = device_type
    if profile == "basic":
        return f"basic profile not implemented for vendor={vendor!r}"
    if profile == "standard":
        return f"standard profile not implemented for vendor={vendor!r}"
    return f"unsupported profile {profile!r}"
