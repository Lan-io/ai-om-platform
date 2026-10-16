# Vendor plugin registry

Active contributors: LanPZ, Lan-io

## Purpose

The registry maps the inventory `vendor` string to a plugin object. Collection asks the plugin whether it supports a profile, which commands to run and how to parse the output. Vendor differences live in plugins and parsers. Collect code never branches on vendor name, hostname or IP.

## Key abstractions

| Name | Where | Role |
| --- | --- | --- |
| `VendorPlugin` | `src/aion/vendors/plugin.py` | Runtime-checkable protocol with a `vendor` attribute and five methods. |
| `PluginRegistry` | `src/aion/vendors/plugin.py` | Name to plugin map: `register`, `get`, `names`, `all_plugins`. |
| `REGISTRY` / `get_plugin` | `src/aion/vendors/__init__.py` | The shared registry instance and lookup helper. |
| `HuaweiPlugin` | `src/aion/vendors/huawei.py` | `vendor = "Huawei"`. |
| `H3CPlugin` | `src/aion/vendors/h3c.py` | `vendor = "H3C"`. |
| `DPtechPlugin` | `src/aion/vendors/dptech.py` | `vendor = "DPtech"`. Branches on `device_type`. |
| `basic_not_implemented_message`, `standard_not_implemented_message`, `default_skip_reason` | `src/aion/vendors/plugin.py` | Shared message text. |

### Protocol methods

| Method | Meaning |
| --- | --- |
| `supports(profile, device_type=None)` | True when the plugin can collect that profile for that device type. |
| `commands(profile, device_type=None)` | A copy of the command table. Raises `ValueError` when unsupported. |
| `parse(profile, raw_outputs)` | Returns the parsed sections, or `{}` for an unknown profile. |
| `skip_reason(profile, device_type=None)` | Batch skip text, or `None` when supported. |
| `not_implemented_message(profile, device_type=None)` | Text of the `ValueError` for single-device collect. The CLI turns it into exit 2. |

## How it works

### Registration

`src/aion/vendors/__init__.py` creates one `PluginRegistry` and registers three plugins, one line each. `register` raises `ValueError` on a duplicate vendor name. `get` returns `None` for an unknown vendor.

### Lookup flow

1. `collect_batch` calls `profile_skip_reason` per device. It uses `get_plugin(vendor)` and then `plugin.skip_reason(profile, device_type)`. No plugin means a skip with a "not implemented for vendor" message.
2. `_collect_profile` calls `get_basic_commands` or `get_standard_commands`. These live in `src/aion/profiles/basic.py` and `standard.py` and import `get_plugin` lazily. They call `plugin.commands(...)`, and raise `ValueError` with the plugin's message for unknown vendors or unsupported types.
3. After the SSH run, `_parse_outputs` calls `plugin.parse(profile, raw_outputs)`.

Plugins import the command lists (`_HUAWEI_BASIC`, `_HUAWEI_STANDARD`, `_H3C_BASIC`, `_H3C_STANDARD`, `_DPTECH_BASIC`, `_DPTECH_LSW_STANDARD`, `_DPTECH_ADX_STANDARD`) from the profile modules and parsers from `src/aion/parsers/`. Plugins return `list(...)` copies so callers cannot mutate the shared tables. The tables themselves are documented in [Profiles](../primitives/profiles.md).

### Support matrix

Taken from each plugin's `supports` method.

| Vendor | basic | standard |
| --- | --- | --- |
| Huawei | any device type | any device type (one table) |
| H3C | any device type | any device type (one table) |
| DPtech | any device type | `switch` (LSW table) and `loadbalancer` (ADX table) only |

Other profile names are unsupported for every vendor. For DPtech, `device_type` is stripped and lower-cased before comparison. Any other type, or a missing one, is skipped in a batch with `standard profile not implemented for vendor='DPtech' device_type=...`.

DPtech basic adds one optional command for switches: `_DPTECH_SWITCH_INTERFACE_STATUS` is inserted before the last command so the running config stays last.

## Integration points

- [Collection engine](collection.md) is the only caller of the registry in the run path.
- Parsers are in [Parsers](parsers/index.md). Command tables are in [Profiles](../primitives/profiles.md).
- `device_type` and `vendor` come from the [Device inventory](../primitives/device-inventory.md).

## Entry points for modification

To add a vendor:

1. Write `src/aion/vendors/<vendor>.py` with a class that has `vendor` and the five methods. Import its command tables from the profile modules and its parsers from `src/aion/parsers/`.
2. Add one `REGISTRY.register(...)` line in `src/aion/vendors/__init__.py`.
3. Add command tables to `src/aion/profiles/` (not to basic, which is frozen) and parser modules with fixtures. Follow the testing rules in `AGENTS.md`.

Do not add vendor checks to `src/aion/collect.py`.

## Key source files

| File | Purpose |
| --- | --- |
| `src/aion/vendors/plugin.py` | Protocol, registry, shared messages. |
| `src/aion/vendors/__init__.py` | Registry instance and registration lines. |
| `src/aion/vendors/huawei.py` | Huawei plugin. |
| `src/aion/vendors/h3c.py` | H3C plugin. |
| `src/aion/vendors/dptech.py` | DPtech plugin. |
| `src/aion/profiles/basic.py` | Basic command tables and `get_basic_commands`. |
| `src/aion/profiles/standard.py` | Standard command tables and `get_standard_commands`. |
