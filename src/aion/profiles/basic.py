"""Basic inspection profile — stage 1: Huawei + H3C + DPtech command tables."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CollectCommand:
    """One command in a collection profile.

    ``section`` is the parser section a series profile may replace.
    ``None`` means the command is not tied to one section, so no series
    profile may replace it.
    """

    name: str  # logical name for structured output
    command: str  # device CLI command
    required: bool = True  # if False, failure is warning only
    is_config: bool = False  # use longer timeout / also write backups/
    section: str | None = None


# Stage-1 Huawei VRP basic profile.
# Same six-command set covers switches (S12700E / S5720), firewalls (USG9560),
# and WLC (AC6005). No device_type command fork; selection is by vendor only
# — never hostname/IP.
_HUAWEI_BASIC: list[CollectCommand] = [
    CollectCommand(name="version", command="display version", required=True),
    CollectCommand(name="esn", command="display esn", required=False),
    CollectCommand(name="cpu", command="display cpu-usage", required=True),
    CollectCommand(name="memory", command="display memory-usage", required=True),
    CollectCommand(
        name="interface_brief",
        command="display interface brief",
        required=True,
    ),
    CollectCommand(
        name="current_configuration",
        command="display current-configuration",
        required=True,
        is_config=True,
    ),
]


# Stage-1 H3C Comware basic profile. Commands are read-only display.
# Differences vs Huawei: serial via device manuinfo; memory command is "display memory".
# Interface brief syntax differs by Comware generation:
#   - Comware 7 (e.g. S10506): display interface brief
#   - Comware 5 (e.g. S5120):  display brief interface
# Both are collected (not required individually); parser uses whichever returns a table.
_H3C_BASIC: list[CollectCommand] = [
    CollectCommand(name="version", command="display version", required=True),
    CollectCommand(
        name="device_manuinfo",
        command="display device manuinfo",
        required=False,
    ),
    CollectCommand(name="cpu", command="display cpu-usage", required=True),
    CollectCommand(name="memory", command="display memory", required=True),
    CollectCommand(
        name="interface_brief",
        command="display interface brief",
        required=False,
    ),
    CollectCommand(
        name="brief_interface",
        command="display brief interface",
        required=False,
    ),
    CollectCommand(
        name="current_configuration",
        command="display current-configuration",
        required=True,
        is_config=True,
    ),
]


# Stage-1 DPtech Conplat basic profile (ADX3000 LB + LSW6600 switch).
# CLI uses "show" (not "display"); config is "show running-config".
# Interface summary:
#   - all types: "show ip interface brief" (L3 Physical/Protocol table)
#   - switch: also "show interface status" (L2/physical ports; optional)
# Serial: "show device manuinfo" (device_serial_number) and/or version Serial Number.
_DPTECH_BASIC: list[CollectCommand] = [
    CollectCommand(name="version", command="show version", required=True),
    CollectCommand(
        name="device_manuinfo",
        command="show device manuinfo",
        required=False,
    ),
    CollectCommand(name="cpu", command="show cpu-usage", required=True),
    CollectCommand(name="memory", command="show memory", required=True),
    CollectCommand(
        name="interface_brief",
        command="show ip interface brief",
        required=True,
    ),
    CollectCommand(
        name="current_configuration",
        command="show running-config",
        required=True,
        is_config=True,
    ),
]

# LSW switch L2 ports do not appear in "show ip interface brief".
# Optional — LB (ADX) does not need this; unknown command must not fail collect.
_DPTECH_SWITCH_INTERFACE_STATUS = CollectCommand(
    name="interface_status",
    command="show interface status",
    required=False,
)


def get_basic_commands(
    vendor: str,
    device_type: str | None = None,
    model: str | None = None,
    software: str | None = None,
) -> list[CollectCommand]:
    """
    Return basic profile commands for the given vendor.

    Stage 1: Huawei, H3C, DPtech. Other vendors raise ValueError.

    ``device_type`` selects vendor+type variants when needed. Huawei
    switch / firewall / WLC share one table. DPtech switch adds optional
    ``show interface status``. Selection must not use hostname/IP.
    Dispatch is the vendor plugin registry (R1), not if/elif on vendor.
    ``model`` and ``software`` are accepted so collect can pass the same
    arguments to every profile. Basic stays frozen and does not branch on them.
    """
    _ = model, software
    from aion.vendors import basic_not_implemented_message, get_plugin

    plugin = get_plugin(vendor)
    if plugin is None or not plugin.supports("basic", device_type):
        raise ValueError(basic_not_implemented_message(vendor))
    return plugin.commands("basic", device_type)


SUPPORTED_BASIC_VENDORS = ("Huawei", "H3C", "DPtech")
ProfileName = Literal["basic"]


def supports_basic_profile(vendor: str) -> bool:
    """True when stage-1 basic commands exist for this vendor."""
    from aion.vendors import get_plugin

    plugin = get_plugin(vendor)
    return plugin is not None and plugin.supports("basic", None)
