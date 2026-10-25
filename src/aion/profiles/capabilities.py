"""Standard command candidates selected by vendor, model series, and software.

Collect asks this module for a copy of the vendor command table. A registered
series may replace or append logical commands. A ``replaces`` edit applies
only when the existing command's ``section`` is the profile's section. A
missing target, a target in another section, or a new name that already
belongs to another command leaves the table unchanged and does not append.
A rename (the new logical name differs from the replaced name) applies only
for sections in ``RENAME_PLUMBED_SECTIONS``. Other sections may change the
CLI string and must keep the logical name. Selection uses the inventory
``model`` text and a software version string. It does not read device id,
hostname, address, or the report date. An unknown model, or a model whose
recorded software does not contain the verified token, keeps the generic
table. Missing or blank software is not verified.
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
    append. A different logical name is applied only for a plumbed section.
    ``None`` appends a new optional command in the profile's section when
    that name is absent.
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


# Sections whose parsers recompute logical names through
# ``section_command_names``. A ``replaces`` edit may change the logical name
# only here. Elsewhere it may change the CLI string and must keep the name,
# because the parser still reads the original key and would otherwise see
# empty text with no ``command_failed``.
RENAME_PLUMBED_SECTIONS: frozenset[tuple[str, str]] = frozenset({("H3C", "alarms")})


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


def _has_whole_token(text: str | None, wanted: str) -> bool:
    """Case-insensitive whole alphanumeric token match. Blank input never matches."""
    token = wanted.strip().upper()
    if not token or text is None:
        return False
    return token in {part.upper() for part in _MODEL_TOKEN_RE.findall(str(text))}


def model_has_series(model: str | None, series: str) -> bool:
    """True when ``series`` is a whole token of the inventory or identity model.

    ``USG9560`` matches ``USG9560`` and ``Secospace USG9560``. It does not
    match a longer token such as ``USG95600``.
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
            out = _apply_one(
                out, spec, vendor=profile.vendor, section=profile.section
            )
    return out


def apply_series_commands(
    vendor: str,
    commands: list[CollectCommand],
    model: str | None,
    software: str | None = None,
) -> list[CollectCommand]:
    """Return ``commands`` with registered series replacements applied."""
    return _apply_profiles(commands, _matching_profiles(vendor, model, software))


def _apply_one(
    commands: list[CollectCommand],
    spec: SeriesCommand,
    *,
    vendor: str,
    section: str,
) -> list[CollectCommand]:
    """Apply one series edit inside ``section``.

    ``replaces`` swaps a command only when its name is the target and its
    ``section`` is ``section``. A missing target, a command that belongs to
    another section, or a new name that already names a different command
    returns ``commands`` unchanged. A rename (``spec.name != spec.replaces``)
    outside ``RENAME_PLUMBED_SECTIONS`` does the same. ``replaces is None``
    appends an optional command in ``section`` when that name is absent.
    """
    if spec.replaces is not None:
        if any(old.name == spec.name and old.name != spec.replaces for old in commands):
            return commands
        if spec.name != spec.replaces and (vendor, section) not in RENAME_PLUMBED_SECTIONS:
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


def section_command_names(
    vendor: str,
    section: str,
    generic_names: Sequence[str],
    model: str | None,
    software: str | None = None,
) -> tuple[str, ...]:
    """Logical command names a section reads, generic chain plus series edits.

    ``generic_names`` are the caller's declared inputs for ``section``, so the
    generic chain has one owner and a new vendor or section needs no entry
    here. Each name is edited as a member of ``section`` by ``_apply_one``,
    the same helper collect uses, and only profiles for ``section`` apply.
    The vendor's other logical names are visible to that helper, so a new
    name that already belongs to another command is rejected here as well as
    in collect. A ``replaces`` target outside the generic names leaves this
    chain unchanged and does not append. Order is the candidate order. A
    name that is not in the collected meta is ignored by ``command_failed``.
    """
    if not generic_names:
        return ()
    table = _vendor_standard_commands(vendor)
    by_name = {command.name: command for command in table}
    generic_rows: list[CollectCommand] = []
    for name in generic_names:
        existing = by_name.get(name)
        if existing is not None and existing.section == section:
            generic_rows.append(existing)
        else:
            generic_rows.append(
                CollectCommand(
                    name=name,
                    command=name if existing is None else existing.command,
                    required=False if existing is None else existing.required,
                    is_config=False if existing is None else existing.is_config,
                    section=section,
                )
            )
    wanted = set(generic_names)
    context_names = {command.name for command in table if command.name not in wanted}
    context = [command for command in table if command.name in context_names]
    edited = _apply_profiles(
        [*context, *generic_rows],
        _matching_profiles(vendor, model, software, section=section),
    )
    return tuple(command.name for command in edited if command.name not in context_names)


def _vendor_standard_commands(vendor: str) -> list[CollectCommand]:
    """Unedited standard table, so a section chain can see other logical names.

    Vendors that need a device type to select a table (DPtech) contribute no
    context. No series profile is registered for them. Import is local:
    vendor plugins import this module.
    """
    from aion.vendors import get_plugin

    plugin = get_plugin(vendor)
    if plugin is None or not plugin.supports("standard"):
        return []
    return list(plugin.commands("standard"))
