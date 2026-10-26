"""H3C Comware plugin — command tables from profiles, parsers from parsers.

Standard parse selects the alarm candidate names and passes that tuple into
the parser. The parser does not import profiles.
"""

from __future__ import annotations

from typing import Any

from aion.parsers.h3c_basic import parse_h3c_basic
from aion.parsers.h3c_standard import (
    h3c_plumbed_inputs,
    h3c_supplied_alarm_names,
    parse_h3c_standard,
)
from aion.profiles.basic import CollectCommand, _H3C_BASIC
from aion.profiles.capabilities import section_command_names
from aion.profiles.standard import _H3C_STANDARD
from aion.vendors.plugin import (
    basic_not_implemented_message,
    default_skip_reason,
    standard_not_implemented_message,
)


class H3CPlugin:
    vendor = "H3C"

    def supports(self, profile: str, device_type: str | None = None) -> bool:
        _ = device_type
        return profile in ("basic", "standard")

    def commands(
        self, profile: str, device_type: str | None = None
    ) -> list[CollectCommand]:
        _ = device_type
        if profile == "basic":
            return list(_H3C_BASIC)
        if profile == "standard":
            return list(_H3C_STANDARD)
        raise ValueError(self.not_implemented_message(profile, device_type))

    def plumbed_sections(self) -> dict[str, tuple[str, ...]]:
        """Sections whose parser reads series-edited logical names.

        ``h3c_plumbed_inputs`` is the owner. This method rejects a section
        the parser does not read, before command selection can rename it.
        """
        declared = {
            section: tuple(names) for section, names in h3c_plumbed_inputs().items()
        }
        h3c_supplied_alarm_names(declared)
        return declared

    def parse(
        self,
        profile: str,
        raw_outputs: dict[str, str],
        model: str | None = None,
        software: str | None = None,
    ) -> dict[str, Any]:
        if profile == "basic":
            return parse_h3c_basic(raw_outputs)
        if profile == "standard":
            chains = {
                section: section_command_names(
                    self.vendor,
                    section,
                    generic,
                    model,
                    software=software,
                )
                for section, generic in self.plumbed_sections().items()
            }
            return parse_h3c_standard(
                raw_outputs,
                alarm_names=h3c_supplied_alarm_names(chains),
            )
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
