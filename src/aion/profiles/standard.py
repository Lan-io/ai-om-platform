"""Standard inspection profile — Huawei + H3C + DPtech LSW + ADX."""

from __future__ import annotations

from aion.profiles.basic import CollectCommand

# Huawei VRP standard — docs/profiles.md (dev-02 S12700E 点名锁定).
# All required=False: CSS vs iStack, temperature vs environment, NTP syntax
# must not fail the device. Selection is by vendor only — never hostname/IP.
# Dual commands (stack/css, environment/temperature, ntp/ntp_service) are
# both collected; the parser keeps whichever produced useful output.
# ``section`` is the parser input section when the command belongs to exactly
# one section. A command read by several sections stays untagged.
_HUAWEI_STANDARD: list[CollectCommand] = [
    CollectCommand(name="device", command="display device", required=False),
    CollectCommand(name="stack", command="display stack", required=False),
    CollectCommand(name="css_status", command="display css status", required=False),
    CollectCommand(name="power", command="display power", required=False, section="power"),
    CollectCommand(name="fan", command="display fan", required=False, section="fans"),
    CollectCommand(name="environment", command="display environment", required=False),
    CollectCommand(
        name="temperature",
        command="display temperature all",
        required=False,
        section="temperature",
    ),
    CollectCommand(
        name="health",
        command="display health",
        required=False,
        section="temperature",
    ),
    CollectCommand(
        name="alarm_active",
        command="display alarm active",
        required=False,
        section="alarms",
    ),
    CollectCommand(
        name="trapbuffer",
        command="display trapbuffer size 50",
        required=False,
        section="traps",
    ),
    CollectCommand(
        name="logbuffer",
        command="display logbuffer size 50",
        required=False,
        section="logs",
    ),
    CollectCommand(name="clock", command="display clock", required=False),
    CollectCommand(
        name="ntp",
        command="display ntp status",
        required=False,
        section="ntp",
    ),
    CollectCommand(
        name="ntp_service",
        command="display ntp-service status",
        required=False,
        section="ntp",
    ),
]

# H3C Comware — docs/profiles.md (dev-01 S10506 点名锁定).
# All required=False. Dual commands (irf / irf_configuration, ntp / ntp-service,
# power / power-supply) are both collected; parser keeps useful output.
# Never select by hostname/IP.
# ``section`` matches the parser input section for a command that belongs to
# exactly one section. ``environment`` is the H3C temperature table.
_H3C_STANDARD: list[CollectCommand] = [
    CollectCommand(name="device", command="display device", required=False),
    CollectCommand(name="irf", command="display irf", required=False),
    CollectCommand(
        name="irf_configuration",
        command="display irf configuration",
        required=False,
    ),
    CollectCommand(name="power", command="display power", required=False, section="power"),
    CollectCommand(
        name="power_supply",
        command="display power-supply",
        required=False,
        section="power",
    ),
    CollectCommand(name="fan", command="display fan", required=False, section="fans"),
    CollectCommand(
        name="environment",
        command="display environment",
        required=False,
        section="temperature",
    ),
    CollectCommand(
        name="alarm",
        command="display alarm",
        required=False,
        section="alarms",
    ),
    CollectCommand(
        name="logbuffer",
        command="display logbuffer size 50",
        required=False,
        section="logs",
    ),
    CollectCommand(name="clock", command="display clock", required=False),
    CollectCommand(
        name="ntp",
        command="display ntp status",
        required=False,
        section="ntp",
    ),
    CollectCommand(
        name="ntp_service",
        command="display ntp-service status",
        required=False,
        section="ntp",
    ),
]

# DPtech Conplat LSW — docs/profiles.md (dev-05 LSW6600 点名锁定).
# All required=False. LSW table only — do not merge ADX commands here.
# Never select by hostname/IP.
# ``environment`` is a power, fan, and temperature input, so it stays untagged.
_DPTECH_LSW_STANDARD: list[CollectCommand] = [
    CollectCommand(name="device", command="show device", required=False),
    CollectCommand(name="stack", command="show vsm", required=False),
    CollectCommand(
        name="power",
        command="show environment power",
        required=False,
        section="power",
    ),
    CollectCommand(
        name="fan",
        command="show environment fan",
        required=False,
        section="fans",
    ),
    CollectCommand(
        name="environment",
        command="show environment",
        required=False,
    ),
    CollectCommand(
        name="log",
        command="show logging syslog recent 50",
        required=False,
        section="logs",
    ),
    CollectCommand(name="clock", command="show clock", required=False),
    CollectCommand(name="ntp", command="show ntp status", required=False, section="ntp"),
]

# DPtech ADX — docs/profiles.md (dev-03 ADX3000 点名锁定).
# Independent table. HA is hotbackup, not VSM. No show alarm / show vsm.
# Never select by hostname/IP.
_DPTECH_ADX_STANDARD: list[CollectCommand] = [
    CollectCommand(name="device", command="show device", required=False),
    CollectCommand(name="ha", command="show hotbackup state", required=False),
    CollectCommand(
        name="ha_config",
        command="show hotbackup configuration",
        required=False,
    ),
    CollectCommand(
        name="power",
        command="show environment power",
        required=False,
        section="power",
    ),
    CollectCommand(
        name="fan",
        command="show environment fan",
        required=False,
        section="fans",
    ),
    CollectCommand(
        name="environment",
        command="show environment",
        required=False,
    ),
    CollectCommand(
        name="log",
        command="show logging syslog recent 50",
        required=False,
        section="logs",
    ),
    CollectCommand(name="clock", command="show clock", required=False),
    CollectCommand(name="ntp", command="show ntp status", required=False, section="ntp"),
]

# Log/trap buffers can be slow; collect uses config-length timeout.
STANDARD_LONG_TIMEOUT_NAMES = frozenset({"trapbuffer", "logbuffer", "log"})

SUPPORTED_STANDARD_VENDORS = ("Huawei", "H3C", "DPtech")


def get_standard_commands(
    vendor: str,
    device_type: str | None = None,
    model: str | None = None,
    software: str | None = None,
) -> list[CollectCommand]:
    """
    Return standard profile commands for the given vendor.

    Huawei and H3C: one table per vendor. DPtech: switch → LSW table,
    loadbalancer → ADX table (separate; never merge). Never hostname/IP.
    ``model`` and ``software`` select a registered series chain (see
    ``profiles/capabilities``). Omitted or unknown models, and software that
    does not contain the verified token, keep the generic table.
    Dispatch is the vendor plugin registry (R1), not if/elif on vendor.
    """
    from aion.profiles.capabilities import (
        apply_series_commands,
        plumbed_rename_sections,
    )
    from aion.vendors import get_plugin, standard_not_implemented_message

    plugin = get_plugin(vendor)
    if plugin is None:
        raise ValueError(standard_not_implemented_message(vendor))
    if not plugin.supports("standard", device_type):
        raise ValueError(plugin.not_implemented_message("standard", device_type))
    return apply_series_commands(
        vendor,
        plugin.commands("standard", device_type),
        model,
        software=software,
        rename_sections=plumbed_rename_sections(vendor, plugin.plumbed_sections()),
    )


def supports_standard_profile(
    vendor: str,
    device_type: str | None = None,
) -> bool:
    """True when standard commands exist for this vendor (+ type when needed)."""
    from aion.vendors import get_plugin

    plugin = get_plugin(vendor)
    return plugin is not None and plugin.supports("standard", device_type)
