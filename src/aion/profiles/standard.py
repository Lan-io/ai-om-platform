"""Standard inspection profile — Huawei first (dev-02 locked table)."""

from __future__ import annotations

from aion.profiles.basic import CollectCommand

# Huawei VRP standard — docs/profiles.md (dev-02 S12700E 点名锁定).
# All required=False: CSS vs iStack, temperature vs environment, NTP syntax
# must not fail the device. Selection is by vendor only — never hostname/IP.
# Dual commands (stack/css, environment/temperature, ntp/ntp_service) are
# both collected; the parser keeps whichever produced useful output.
_HUAWEI_STANDARD: list[CollectCommand] = [
    CollectCommand(name="device", command="display device", required=False),
    CollectCommand(name="stack", command="display stack", required=False),
    CollectCommand(name="css_status", command="display css status", required=False),
    CollectCommand(name="power", command="display power", required=False),
    CollectCommand(name="fan", command="display fan", required=False),
    CollectCommand(name="environment", command="display environment", required=False),
    CollectCommand(
        name="temperature",
        command="display temperature all",
        required=False,
    ),
    CollectCommand(name="health", command="display health", required=False),
    CollectCommand(
        name="alarm_active",
        command="display alarm active",
        required=False,
    ),
    CollectCommand(
        name="trapbuffer",
        command="display trapbuffer size 50",
        required=False,
    ),
    CollectCommand(
        name="logbuffer",
        command="display logbuffer size 50",
        required=False,
    ),
    CollectCommand(name="clock", command="display clock", required=False),
    CollectCommand(name="ntp", command="display ntp status", required=False),
    CollectCommand(
        name="ntp_service",
        command="display ntp-service status",
        required=False,
    ),
]

# Log/trap buffers can be slow; collect uses config-length timeout.
STANDARD_LONG_TIMEOUT_NAMES = frozenset({"trapbuffer", "logbuffer"})

SUPPORTED_STANDARD_VENDORS = ("Huawei",)


def get_standard_commands(
    vendor: str,
    device_type: str | None = None,
) -> list[CollectCommand]:
    """
    Return standard profile commands for the given vendor.

    T2: Huawei only. Other vendors raise ValueError (CLI → exit 2).
    ``device_type`` is accepted for the same signature as basic; Huawei
    switch / firewall / WLC share one table. Never select by hostname/IP.
    """
    _ = device_type  # reserved; Huawei has no type fork in T2
    if vendor == "Huawei":
        return list(_HUAWEI_STANDARD)
    raise ValueError(
        f"Standard profile not implemented for vendor={vendor!r} "
        f"(supported: Huawei)."
    )


def supports_standard_profile(vendor: str) -> bool:
    """True when standard commands exist for this vendor (T2: Huawei only)."""
    return vendor in SUPPORTED_STANDARD_VENDORS
