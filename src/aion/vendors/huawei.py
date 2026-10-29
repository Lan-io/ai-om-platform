"""Huawei VRP plugin — command tables imported from profiles, parsers unchanged."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from aion.parsers.huawei_basic import parse_huawei_basic
from aion.parsers.huawei_standard import parse_huawei_standard
from aion.profiles.basic import CollectCommand, _HUAWEI_BASIC
from aion.profiles.standard import _HUAWEI_STANDARD
from aion.vendors.plugin import (
    basic_not_implemented_message,
    default_skip_reason,
    standard_not_implemented_message,
)


class HuaweiPlugin:
    vendor = "Huawei"

    def supports(self, profile: str, device_type: str | None = None) -> bool:
        _ = device_type
        return profile in ("basic", "standard")

    def commands(
        self, profile: str, device_type: str | None = None
    ) -> list[CollectCommand]:
        _ = device_type
        if profile == "basic":
            return list(_HUAWEI_BASIC)
        if profile == "standard":
            return list(_HUAWEI_STANDARD)
        raise ValueError(self.not_implemented_message(profile, device_type))

    def plumbed_sections(self) -> dict[str, tuple[str, ...]]:
        """Huawei does not rename logical command names."""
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
        # The USG temperature command is chosen before collect runs. The parser
        # tells the two temperature layouts apart from the text itself.
        # ``commands`` is the planned table. This plugin does not read it.
        _ = model, software, commands
        if profile == "basic":
            return parse_huawei_basic(raw_outputs)
        if profile == "standard":
            return parse_huawei_standard(raw_outputs)
        return {}

    def skip_reason(self, profile: str, device_type: str | None = None) -> str | None:
        if self.supports(profile, device_type):
            return None
        return default_skip_reason(self.vendor, profile, device_type)

    def not_implemented_message(
        self, profile: str, device_type: str | None = None
    ) -> str:
        _ = device_type
        if profile == "basic":
            return basic_not_implemented_message(self.vendor)
        return standard_not_implemented_message(self.vendor)
