"""Standard command candidates selected by vendor, model series, and software.

Collect asks this module for a copy of the vendor command table. A registered
series may replace or append logical commands. A ``replaces`` edit applies
only when the existing command's ``section`` is the profile's section. A
missing target, a target in another section, or a new name that already
belongs to another command leaves the table unchanged and does not append.
A rename (the new logical name differs from the replaced name) applies only
when the caller passes that section in ``rename_sections``. The caller builds
that set with ``plumbed_rename_sections`` from the vendor plugin's
``plumbed_sections`` map. The parser owns the map. An empty set accepts no
renames. Other sections may change the CLI string and must keep the logical
name. Selection uses the inventory ``model`` text and a software version
string. It does not read device id, hostname, address, or the report date.
An unknown model, or a model whose recorded software does not contain the
verified token, keeps the generic table. Missing or blank software is not
verified.

``ConfirmedUnsupported`` records commands a series and release does not
have. It never edits the command table. Collect uses it only to mark a
CLI-rejected command as ``unsupported`` in the meta (LAN-157).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from aion.profiles.basic import CollectCommand

_MODEL_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True)
class SeriesCommand:
    """One logical command contributed by a series profile.

    ``replaces`` swaps that logical name only when the existing command's
    ``section`` is the profile's section, and keeps the generic ``required``
    flag. A missing target, a target in another section, or a new name that
    already names another command leaves the table unchanged and does not
    append. A different logical name is applied only when the parser reads
    that section's renamed candidates. ``None`` appends a new optional
    command in the profile's section when that name is absent.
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


def series_profiles() -> tuple[SeriesProfile, ...]:
    """Registered series chains. Tests may patch this tuple."""
    return _SERIES_PROFILES


@dataclass(frozen=True)
class ConfirmedUnsupported:
    """Logical commands a series and release is known not to support.

    Collect still runs these commands, so the daily raw keeps the device's
    reply as evidence. A command is marked ``unsupported`` in the meta only
    when the device rejects it at the CLI and this entry matches. A timeout
    or SSH error is never marked. The section stays unevaluated either way.
    ``basis`` names the manual that has no such command.
    """

    vendor: str
    series: tuple[str, ...]
    section: str
    names: tuple[str, ...]
    verified_software: str
    basis: str


# These H3C access-switch releases have no current-alarm command. Each one
# rejects ``display alarm`` on the live device (raw since 2026-10). The
# official command references list only ``display transceiver alarm``
# (transceiver alarms) and ``display rmon alarm`` (user RMON thresholds).
# Neither is a device alarm table, and neither is registered as a fallback.
# The series token is a whole token of the inventory model. The software
# token must appear in the same-day basic identity ``software_version``.
_CONFIRMED_UNSUPPORTED: tuple[ConfirmedUnsupported, ...] = (
    ConfirmedUnsupported(
        vendor="H3C",
        series=("S5120",),
        section="alarms",
        names=("alarm",),
        verified_software="2202P06",
        basis="S5120-EI Release 2202 Fundamentals Command Reference, Device Management",
    ),
    ConfirmedUnsupported(
        vendor="H3C",
        series=("S5120",),
        section="alarms",
        names=("alarm",),
        verified_software="1513P62",
        basis="S5120-SI Release 1513 Fundamentals Command Reference, Device Management",
    ),
    ConfirmedUnsupported(
        vendor="H3C",
        series=("S5130S",),
        section="alarms",
        names=("alarm",),
        verified_software="6113",
        basis="S5130S-HI R612x / R63xx Command Reference index",
    ),
)


def confirmed_unsupported() -> tuple[ConfirmedUnsupported, ...]:
    """Registered unsupported commands. Tests may patch this tuple."""
    return _CONFIRMED_UNSUPPORTED


def confirmed_unsupported_names(
    vendor: str,
    model: str | None,
    software: str | None,
) -> frozenset[str]:
    """Logical names this vendor, model, and software cannot run.

    Matching follows ``SeriesProfile``: whole model token and whole software
    token. Unknown or blank software matches nothing.
    """
    names: set[str] = set()
    for entry in confirmed_unsupported():
        if entry.vendor != vendor:
            continue
        if not any(model_has_series(model, series) for series in entry.series):
            continue
        if not software_has_token(software, entry.verified_software):
            continue
        names.update(entry.names)
    return frozenset(names)


def _has_whole_token(text: str | None, wanted: str) -> bool:
    """Case-insensitive whole alphanumeric token match. Blank input never matches."""
    token = wanted.strip().upper()
    if not token or text is None:
        return False
    return token in {part.upper() for part in _MODEL_TOKEN_RE.findall(str(text))}


def model_has_series(model: str | None, series: str) -> bool:
    """True when ``series`` is a whole token of ``model``.

    Collect passes the inventory ``model``. ``USG9560`` matches ``USG9560``
    and ``Secospace USG9560``. It does not match a longer token such as
    ``USG95600``.
    """
    return _has_whole_token(model, series)


def software_has_token(software: str | None, verified: str) -> bool:
    """True when ``verified`` is a whole token of the recorded software string.

    ``V500R001C60SPC500`` matches ``5.160 (USG9560 V500R001C60SPC500)``.
    Empty software, a different release, and an empty verified token do not
    match. Unknown software is not treated as verified.
    """
    return _has_whole_token(software, verified)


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
) -> tuple[SeriesProfile, ...]:
    """Every registered profile for this vendor, model, and software.

    Profiles are applied in registration order, so a name taken by one
    section is visible to the next profile.
    """
    matched: list[SeriesProfile] = []
    for profile in series_profiles():
        if _profile_matches(profile, vendor, model, software):
            matched.append(profile)
    return tuple(matched)


def _apply_profiles(
    commands: list[CollectCommand],
    profiles: tuple[SeriesProfile, ...],
    *,
    rename_sections: frozenset[str],
) -> list[CollectCommand]:
    out = list(commands)
    for profile in profiles:
        for spec in profile.commands:
            out = _apply_one(
                out,
                spec,
                section=profile.section,
                rename_sections=rename_sections,
            )
    _require_unique_names(out)
    return out


def plumbed_rename_sections(vendor: str, declared: object) -> frozenset[str]:
    """Sections whose parser reads series-edited logical names.

    ``declared`` is the vendor plugin's ``plumbed_sections`` value. This
    function does not look up a plugin. The value must be a dict whose keys
    are non-empty strings. An empty dict accepts no renames.
    """
    if not isinstance(declared, dict):
        raise ValueError(f"{vendor} plumbed_sections must return a dict")
    sections: set[str] = set()
    for key in declared:
        if not isinstance(key, str) or not key:
            raise ValueError(f"{vendor} plumbed section must be a non-empty string")
        sections.add(key)
    return frozenset(sections)


def _require_unique_names(commands: Sequence[CollectCommand]) -> None:
    """Reject a table that would store two rows under one logical name."""
    seen: set[str] = set()
    for command in commands:
        if command.name in seen:
            raise ValueError(
                "series profile produced duplicate logical command name "
                f"{command.name!r}"
            )
        seen.add(command.name)


def apply_series_commands(
    vendor: str,
    commands: list[CollectCommand],
    model: str | None,
    software: str | None = None,
    *,
    rename_sections: frozenset[str] = frozenset(),
) -> list[CollectCommand]:
    """Return ``commands`` with registered series replacements applied.

    ``rename_sections`` is the only set of sections that may change a logical
    name. The default is empty, so a caller that omits the set cannot rename.
    """
    return _apply_profiles(
        commands,
        _matching_profiles(vendor, model, software),
        rename_sections=rename_sections,
    )


def _apply_one(
    commands: list[CollectCommand],
    spec: SeriesCommand,
    *,
    section: str,
    rename_sections: frozenset[str],
) -> list[CollectCommand]:
    """Apply one series edit inside ``section``.

    ``replaces`` swaps a command only when its name is the target and its
    ``section`` is ``section``. A missing target, a command that belongs to
    another section, or a new name that already names a different command
    returns ``commands`` unchanged. A rename (``spec.name != spec.replaces``)
    for a section the parser does not read does the same. ``replaces is None``
    appends an optional command in ``section`` when that name is absent.
    """
    if spec.replaces is not None:
        if any(old.name == spec.name and old.name != spec.replaces for old in commands):
            return commands
        if spec.name != spec.replaces and section not in rename_sections:
            return commands
        found = False
        replaced: list[CollectCommand] = []
        for old in commands:
            if old.name != spec.replaces or old.section != section:
                replaced.append(old)
                continue
            found = True
            replaced.append(
                CollectCommand(
                    name=spec.name,
                    command=spec.command,
                    required=old.required,
                    is_config=old.is_config,
                    section=old.section,
                )
            )
        if found:
            return replaced
        return commands
    if any(old.name == spec.name for old in commands):
        return commands
    return [
        *commands,
        CollectCommand(
            name=spec.name,
            command=spec.command,
            required=False,
            section=section,
        ),
    ]
