"""Basic inspection profile — stage 1: Huawei + H3C command tables."""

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


# Stage-1 Huawei VRP basic profile for switches such as S12700E / S5720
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


def get_basic_commands(vendor: str) -> list[CollectCommand]:
    """
    Return basic profile commands for the given vendor.

    Stage 1: Huawei and H3C. Other vendors raise ValueError.
    """
    if vendor == "Huawei":
        return list(_HUAWEI_BASIC)
    if vendor == "H3C":
        return list(_H3C_BASIC)
    raise ValueError(
        f"Basic profile not implemented for vendor={vendor!r} in stage 1 "
        f"(supported: Huawei, H3C)."
    )


ProfileName = Literal["basic"]
