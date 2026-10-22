"""Standard command candidates selected by vendor, model series, and software.

Collect asks this module for a copy of the vendor command table. A registered
series may replace or append logical commands. Selection uses the inventory
``model`` text and a software version string. It does not read device id,
hostname, address, or the report date. An unknown model, or a model whose
recorded software does not contain the verified token, keeps the generic table.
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


# USG9560 software V500R001C60SPC500 accepts ``display temperature`` and
# rejects ``display temperature all`` (too many parameters). The no-argument
# form returns slot sensor rows (current value under the Temp column).
# ``display health`` on this series is a CPU/memory table and is not a
# candidate. ``display environment`` is unrecognized. The series token is the
# inventory model. The software token must appear in the same-day basic
# identity ``software_version``. Another release, or a missing identity, keeps
# ``display temperature all``.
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

# Generic logical names a parser walks when no series profile matches.
# H3C has no verified active-alarm alternative: Release 2202 / 1513 / 6113
# reject ``display alarm``, and trapbuffer is a historical trap buffer, not
# a current-alarm table. Huawei temperature is not a parser chain. The
# command string changes in ``apply_series_commands``; the parser tells the
# sensor table from the text.
_SECTION_DEFAULTS: dict[tuple[str, str], tuple[str, ...]] = {
    ("H3C", "alarms"): ("alarm",),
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


def software_has_token(software: str | None, verified: str) -> bool:
    """True when ``verified`` is a whole token of the recorded software string.

    ``V500R001C60SPC500`` matches ``5.160 (USG9560 V500R001C60SPC500)``.
    Empty software, a different release, and an empty verified token do not
    match. Unknown software is not treated as verified.
    """
    wanted = verified.strip().upper()
    if not wanted or software is None:
        return False
    text = str(software).strip()
    if not text:
        return False
    return wanted in {token.upper() for token in _MODEL_TOKEN_RE.findall(text)}


def _profile_matches(
    profile: SeriesProfile,
    vendor: str,
    model: str | None,
    software: str | None,
) -> bool:
    if profile.vendor != vendor:
        return False
    if not any(model_has_series(model, series) for series in profile.series):
        return False
    return software_has_token(software, profile.verified_software)


def _matching_profiles(
    vendor: str,
    model: str | None,
    software: str | None,
    section: str | None = None,
) -> tuple[SeriesProfile, ...]:
    matched: list[SeriesProfile] = []
    for profile in series_profiles():
        if section is not None and profile.section != section:
            continue
        if _profile_matches(profile, vendor, model, software):
            matched.append(profile)
    return tuple(matched)


def _apply_profiles(
    commands: list[CollectCommand],
    profiles: tuple[SeriesProfile, ...],
) -> list[CollectCommand]:
    out = list(commands)
    for profile in profiles:
        for spec in profile.commands:
            out = _apply_one(out, spec)
    return out


def apply_series_commands(
    vendor: str,
    commands: list[CollectCommand],
    model: str | None,
    software: str | None = None,
) -> list[CollectCommand]:
    """Return ``commands`` with registered series replacements applied."""
    return _apply_profiles(commands, _matching_profiles(vendor, model, software))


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
    software: str | None = None,
) -> tuple[str, ...]:
    """Logical command names a section reads, generic chain plus series edits.

    The edit is ``_apply_one``, the same helper collect uses, limited to
    profiles for ``section``. A section with no generic chain is not a parser
    walk: Huawei temperature selection stays in ``apply_series_commands``.
    Order is the candidate order. A name that is not in the collected meta is
    ignored by ``command_failed``.
    """
    generic_names = _SECTION_DEFAULTS.get((vendor, section))
    if not generic_names:
        return ()
    generic = [
        CollectCommand(name=name, command=name, required=False) for name in generic_names
    ]
    edited = _apply_profiles(
        generic,
        _matching_profiles(vendor, model, software, section=section),
    )
    return tuple(command.name for command in edited)
