"""Built-in vendor plugins (Huawei / H3C / DPtech). No extra vendors here."""

from __future__ import annotations

from aion.vendors.dptech import DPtechPlugin
from aion.vendors.h3c import H3CPlugin
from aion.vendors.huawei import HuaweiPlugin
from aion.vendors.plugin import (
    PluginRegistry,
    VendorPlugin,
    basic_not_implemented_message,
    standard_not_implemented_message,
)

REGISTRY = PluginRegistry()
REGISTRY.register(HuaweiPlugin())
REGISTRY.register(H3CPlugin())
REGISTRY.register(DPtechPlugin())


def get_plugin(vendor: str) -> VendorPlugin | None:
    """Return the plugin for ``vendor``, or None if unregistered."""
    return REGISTRY.get(vendor)


__all__ = [
    "REGISTRY",
    "PluginRegistry",
    "VendorPlugin",
    "basic_not_implemented_message",
    "get_plugin",
    "standard_not_implemented_message",
]
