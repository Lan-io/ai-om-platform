"""Basic inspection profile — stage 1 only implements Huawei commands."""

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


# Stage-1 Huawei VRP basic profile for switches such as S12700E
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


def get_basic_commands(vendor: str) -> list[CollectCommand]:
    """
    Return basic profile commands for the given vendor.

    Stage 1: only Huawei is supported. Other vendors raise ValueError.
    """
    if vendor == "Huawei":
        return list(_HUAWEI_BASIC)
    raise ValueError(
        f"Basic profile not implemented for vendor={vendor!r} in stage 1 "
        f"(only Huawei is supported)."
    )


ProfileName = Literal["basic"]
