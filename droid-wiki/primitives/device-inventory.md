# Device inventory

Active contributors: LanPZ, Lan-io

## Purpose

`docs/device-inventory.json` is the only list of devices the platform knows about. Collection, reports, the registration workbook and the cockpit all take their device set from it. Code must not guess devices, hardcode hostnames or IPs, or branch on a single device. Vendor differences go through the `vendor` field and the vendor plugin registry instead.

## Key abstractions

| Field | Rule |
| --- | --- |
| `id` | Stable internal id such as `dev-01`. Used as the directory name under `raw/`, `data/` and `backups/`. Only letters, digits, `_` and `-` are accepted. Must be unique. |
| `hostname` | Matches the real device hostname. Never used as a directory name. |
| `management_ip` | Management address. Never used as a directory name. |
| `vendor` | Exact case: `Huawei`, `H3C` or `DPtech`. Selects the vendor plugin. |
| `device_type` | Lowercase: `switch`, `firewall`, `loadbalancer`, `wlc`. Standard profile support for DPtech depends on it. |
| `role` | Lowercase: `core`, `aggregation`, `border`, `access`. |
| `site` | Site code: `JYFWZX` or `LT`. |
| `tags` | Lowercase English array. Some devices carry `critical`. |
| `enabled` | Defaults to true. Disabled devices are skipped. |
| `username`, `auth_method`, `ssh_port` | Read-only account, `publickey`, and an integer port from 1 to 65535. |
| `ssh_key` | File name only, such as `nmclaw_rsa`. Resolved to `~/.ssh/<ssh_key>`. Mandatory. |

Other fields (`model`, `last_verified`, `notes`) are descriptive.

## How it works

### Loading and validation

`load_inventory` in `src/aion/inventory.py` parses the file and raises `InventoryError` when:

- the file is missing, not UTF-8, or not valid JSON;
- the top level is not an array, or an item is not an object;
- an `id` is missing, contains path characters, or is duplicated.

`get_device` returns one device and also rejects a disabled device, a missing `management_ip`, `username`, `vendor`, `ssh_port` or `ssh_key`, and a bad port. `InventoryError` maps to CLI exit code 2.

### SSH key resolution

`resolve_device_ssh_key` accepts only a file name. Empty values, path separators and `.` or `..` are rejected. The key must exist as `~/.ssh/<ssh_key>`. There is no global key setting and no rotation across keys: a device without `ssh_key` fails collection with exit 2. The deprecated `private_key_path` in `config/settings.yaml` is not used for keys.

### Fleet composition

The current file has 22 devices, all enabled.

| Dimension | Counts |
| --- | --- |
| Vendor | Huawei 11, H3C 8, DPtech 3 |
| Device type | switch 17, firewall 2, loadbalancer 2, wlc 1 |
| Role | access 13, aggregation 4, border 3, core 2 |
| Site | JYFWZX 20, LT 2 |

### Batch eligibility and order

For `--all`, a device is eligible when it is enabled, has a non-empty file-name-only `ssh_key`, and its vendor plugin supports the profile for its `device_type`. Ineligible devices are skipped in a batch. A single `--device-id` run that is ineligible exits 2. Batch order is inventory order, so moving an entry changes the order of collection and of the batch summary rows.

## Integration points

- [Collection engine](../systems/collection.md) loads devices, resolves keys and applies eligibility.
- [Profiles](profiles.md) decide which commands run for the device's vendor and type.
- [Data contract](data-contract.md) uses `id` as the per-device directory name.
- [Analysis](../systems/analysis/index.md) compares the inventory with the day's data to find devices that were not inspected.

## Entry points for modification

- New device: add an entry with a fresh `id`, exact-case `vendor`, lowercase `device_type` and `role`, and an `ssh_key` file that exists under `~/.ssh/`.
- New vendor: add a plugin under `src/aion/vendors/`; do not add `if vendor` branches in collect.
- Do not scan all 22 devices to test an inventory change. Use `--device-id`.

## Key source files

| File | Role |
| --- | --- |
| `docs/device-inventory.json` | The device list |
| `src/aion/inventory.py` | Loading, validation, key resolution |
| `src/aion/vendors/plugin.py` | Plugin interface (`supports`, `commands`, `parse`) |
| `docs/conventions.md` | Naming rules for fields |
