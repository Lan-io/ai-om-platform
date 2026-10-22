"""Standard command candidates selected by vendor and model series.

Collect asks this module for a copy of the vendor command table. A registered
series may replace or append logical commands. Selection uses the inventory
``model`` text only. It does not read device id, hostname, address, or the
report date. An unknown model keeps the generic table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from aion.profiles.basic import CollectCommand

_MODEL_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True)
class SeriesCommand:
    """One logical command contributed by a series profile.

    ``replaces`` swaps that logical name in the generic table and keeps the
    generic ``required`` flag. ``None`` appends a new optional command.
    """

    name: str
    command: str
    replaces: str | None = None


@dataclass(frozen=True)
class SeriesProfile:
    """Verified command chain for one vendor section and model series."""

    vendor: str
    series: tuple[str, ...]
    section: str
    commands: tuple[SeriesCommand, ...]
    verified_software: str


# USG9560 V500R001C60SPC500 accepts ``display temperature`` and rejects
# ``display temperature all`` (too many parameters). The no-argument form
# returns slot sensor rows (current value under the Temp column). ``display
# health`` on this series is a CPU/memory table and is not a candidate.
# ``display environment`` is unrecognized. Checked by a read-only query on
# that software; the series token is the inventory model, not a device id.
_SERIES_PROFILES: tuple[SeriesProfile, ...] = (
    SeriesProfile(
        vendor="Huawei",
        series=("USG9560",),
        section="temperature",
        verified_software="V500R001C60SPC500",
        commands=(
            SeriesCommand(
                name="temperature",
                command="display temperature",
                replaces="temperature",
            ),
        ),
    ),
)

# Generic logical names when no series profile matches. Series profiles
# replace or extend these. H3C has no verified active-alarm alternative:
# Release 2202 / 1513 / 6113 reject ``display alarm``, and trapbuffer is a
# historical trap buffer, not a current-alarm table.
_SECTION_DEFAULTS: dict[tuple[str, str], tuple[str, ...]] = {
    ("H3C", "alarms"): ("alarm",),
    ("Huawei", "temperature"): ("temperature",),
}


def series_profiles() -> tuple[SeriesProfile, ...]:
    """Registered series chains. Tests may patch this tuple."""
    return _SERIES_PROFILES


def model_has_series(model: str | None, series: str) -> bool:
    """True when ``series`` is a whole token of the inventory or identity model.

    ``USG9560`` matches ``USG9560`` and ``Secospace USG9560``. It does not
    match a longer token such as ``USG95600``.
    """
    if model is None:
        return False
    text = str(model).strip()
    if not text:
        return False
    wanted = series.strip().upper()
    if not wanted:
        return False
    return wanted in {token.upper() for token in _MODEL_TOKEN_RE.findall(text)}


def _profile_matches(profile: SeriesProfile, vendor: str, model: str | None) -> bool:
    if profile.vendor != vendor:
        return False
    return any(model_has_series(model, series) for series in profile.series)


def apply_series_commands(
    vendor: str,
    commands: list[CollectCommand],
    model: str | None,
) -> list[CollectCommand]:
    """Return ``commands`` with registered series replacements applied."""
    out = list(commands)
    for profile in series_profiles():
        if not _profile_matches(profile, vendor, model):
            continue
        for spec in profile.commands:
            out = _apply_one(out, spec)
    return out


def _apply_one(commands: list[CollectCommand], spec: SeriesCommand) -> list[CollectCommand]:
    if spec.replaces:
        found = False
        replaced: list[CollectCommand] = []
        for old in commands:
            if old.name != spec.replaces:
                replaced.append(old)
                continue
            found = True
            replaced.append(
                CollectCommand(
                    name=spec.name,
                    command=spec.command,
                    required=old.required,
                    is_config=old.is_config,
                )
            )
        if found:
            return replaced
    if any(old.name == spec.name for old in commands):
        return commands
    return [
        *commands,
        CollectCommand(name=spec.name, command=spec.command, required=False),
    ]


def section_command_names(
    vendor: str,
    section: str,
    model: str | None,
) -> tuple[str, ...]:
    """Logical command names a section reads, generic chain plus series edits.

    Order is the candidate order. The parser walks it. A name that is not in
    the collected meta is ignored by ``command_failed``.
    """
    names = list(_SECTION_DEFAULTS.get((vendor, section), ()))
    for profile in series_profiles():
        if profile.section != section or not _profile_matches(profile, vendor, model):
            continue
        for spec in profile.commands:
            if spec.replaces and spec.replaces in names:
                index = names.index(spec.replaces)
                names[index] = spec.name
            elif spec.name not in names:
                names.append(spec.name)
    return tuple(names)
