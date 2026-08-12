"""Basic inspection profile — stage 1: Huawei + H3C + DPtech command tables."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CollectCommand:
    """One command in a collection profile."""

    name: str  # logical name for structured output
    command: str  # device CLI command
    required: bool = True  # if False, failure is warning only
    is_config: bool = False  # use longer timeout / also write backups/


# Stage-1 Huawei VRP basic profile.
# Same six-command set covers switches (S12700E / S5720) and firewalls (USG9560).
# Verified on live USG9560: all commands accepted; no device_type command fork needed.
# Selection remains by vendor only — never hostname/IP.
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


# Stage-1 DPtech Conplat basic profile (e.g. ADX3000 load balancer).
# CLI uses "show" (not "display"); config is "show running-config".
# Interface summary: "show ip interface brief" (Physical/Protocol table).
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


def get_basic_commands(
    vendor: str,
    device_type: str | None = None,
) -> list[CollectCommand]:
    """
    Return basic profile commands for the given vendor.

    Stage 1: Huawei, H3C, DPtech. Other vendors raise ValueError.

    ``device_type`` is accepted for forward compatibility (e.g. future
    vendor+type command variants). Huawei switch and firewall currently
    share the same command table; selection must not use hostname/IP.
    """
    _ = device_type  # reserved; Huawei firewall reuses switch command set
    if vendor == "Huawei":
        return list(_HUAWEI_BASIC)
    if vendor == "H3C":
        return list(_H3C_BASIC)
    if vendor == "DPtech":
        return list(_DPTECH_BASIC)
    raise ValueError(
        f"Basic profile not implemented for vendor={vendor!r} in stage 1 "
        f"(supported: Huawei, H3C, DPtech)."
    )


ProfileName = Literal["basic"]
