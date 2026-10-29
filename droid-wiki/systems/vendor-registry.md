# Vendor plugin registry

## Purpose

The registry maps an inventory `vendor` string to a plugin. Collection asks the plugin whether a profile is supported, which commands to run, and how to parse the output. Vendor differences therefore live in plugins, command tables and parsers. `aion.collect` never branches on vendor, hostname or IP.

Three packages share the work and have a fixed dependency direction:

```mermaid
flowchart LR
    COL["collect"] --> FAC["profiles.basic / profiles.standard<br/>get_*_commands facades"]
    FAC -.->|"lazy lookup"| REG["vendors<br/>REGISTRY"]
    FAC --> CAP["profiles.capabilities<br/>series edits"]
    REG --> TAB["profiles tables<br/>_HUAWEI_STANDARD, ..."]
    REG --> PAR["parsers.*"]
    COL -->|"parse(..., commands=planned)"| REG
```

`capabilities` does not import `vendors`, and parsers import neither `profiles` nor `vendors` (`tests/test_import_boundaries.py`).

## The plugin protocol

`VendorPlugin` in `src/aion/vendors/plugin.py` is a runtime-checkable `Protocol` with a `vendor` attribute and:

| Method | Contract |
| --- | --- |
| `supports(profile, device_type=None)` | True when the plugin can collect that profile for that device type |
| `commands(profile, device_type=None)` | A **copy** of the generic command table. `ValueError` when unsupported |
| `plumbed_sections()` | Sections whose parser reads caller-supplied command names, mapped to the default names. Empty dict means no renames are allowed |
| `parse(profile, raw_outputs, model=None, software=None, *, commands=None)` | Parsed sections. `commands` is the **planned** table for this run, not the execution result; `None` means the caller passed no table |
| `skip_reason(profile, device_type=None)` | Batch skip text, or `None` when supported |
| `not_implemented_message(profile, device_type=None)` | Text of the `ValueError` for single-device collect (CLI exit 2) |

`PluginRegistry` is a plain name → plugin map. `src/aion/vendors/__init__.py` registers the three built-ins, one line each; a duplicate vendor raises `ValueError`, an unknown one returns `None`.

## Support matrix

| Vendor | basic | standard | `plumbed_sections()` |
| --- | --- | --- | --- |
| Huawei | any type, one table | any type, one table | `{}` |
| H3C | any type, one table | any type, one table | `{"alarms": ("alarm",)}` |
| DPtech | any type; switches get one extra `show interface status` before the running config | `switch` → LSW table, `loadbalancer` → ADX table, anything else skipped | `{}` |

DPtech `device_type` is stripped and lower-cased before comparison. Tables themselves are on [Profiles](../primitives/profiles.md).

## Command selection

`get_standard_commands(vendor, device_type, model, software)` in `src/aion/profiles/standard.py`:

1. Looks up the plugin. Unknown vendor or unsupported type raises `ValueError`.
2. Takes `plugin.commands("standard", device_type)`.
3. Calls `apply_series_commands(vendor, table, model, software, rename_sections=plumbed_rename_sections(vendor, plugin.plumbed_sections()))`.

`software` is the `software_version` of the same day's basic `identity.json`; collect reads it before planning standard and never opens SSH for it. Basic ignores model and software.

### Series profiles

`profiles/capabilities.py` holds `SeriesProfile(vendor, series, section, commands, verified_software)` entries. A profile applies only when the vendor matches, a series token is a **whole token** of the inventory `model` (`USG9560` matches `Secospace USG9560`, not `USG95600`), and `verified_software` is a whole token of the recorded software. Blank software never matches.

Edit rules, all fail-safe (the table is left unchanged, nothing is appended):

| Edit | Applies only when |
| --- | --- |
| `replaces=X`, same name | Command `X` exists and its `section` equals the profile's section. CLI string changes; `required` is kept |
| `replaces=X`, new name | As above, the section is in `rename_sections`, and the new name is not already used |
| `replaces=None` (append) | The name is absent; the new row is optional |

A final check rejects duplicate logical names. The single registered profile today is Huawei USG9560 / `V500R001C60SPC500`: `display temperature all` → `display temperature`.

## Parse dispatch

After the SSH run, `collect._parse_outputs` calls `plugin.parse(profile, raw_outputs, model=..., software=..., commands=planned)`. `raw_outputs` holds only commands with `ok=true`.

- **Huawei and DPtech** ignore `model`, `software` and `commands`. Their parsers recognise layouts from the text itself.
- **H3C standard** builds the alarm chain from the planned table: every row whose `section` is a plumbed section, in table order, regardless of whether it succeeded. The chain is validated by `h3c_supplied_alarm_names` and passed to `parse_h3c_standard(alarm_names=...)`. A planned table with no `alarms` rows is an empty chain and stays unevaluated; it does not fall back to the generic names. Only `commands=None` uses `H3C_ALARM_CANDIDATES`.

The owner of the H3C rename allowlist is `h3c_plumbed_inputs()` in the parser; the plugin forwards it, so there is one copy.

## Adding a vendor

1. Add `src/aion/parsers/<vendor>_basic.py` and `<vendor>_standard.py` against real fixtures under `tests/fixtures/`.
2. Add command tables to `src/aion/profiles/` (never to the frozen basic set of an existing vendor).
3. Add `src/aion/vendors/<vendor>.py` implementing all six methods; return list copies.
4. Register it in `src/aion/vendors/__init__.py`.
5. Run `tests/test_vendor_registry.py`, `tests/test_import_boundaries.py`, `tests/test_lan125_regression.py` and the new vendor tests.

Do not add vendor checks to `src/aion/collect.py`.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/vendors/plugin.py` | Protocol, registry, shared messages |
| `src/aion/vendors/__init__.py` | Registry instance and registrations |
| `src/aion/vendors/huawei.py`, `h3c.py`, `dptech.py` | Plugins |
| `src/aion/profiles/basic.py`, `standard.py` | Tables and `get_*_commands` facades |
| `src/aion/profiles/capabilities.py` | Series profiles and edit rules |
| `tests/test_vendor_registry.py`, `tests/test_lan149_regression.py`, `tests/test_lan154_regression.py` | Registry, series selection, planned-table parsing |
