# Security

Active contributors: LanPZ, Lan-io

## Purpose

This page gathers the trust boundaries of AI-OM-Platform in one place. The platform runs on one Windows machine. It reaches network devices over SSH, writes files, and serves a local web page. It has no cloud side and no model at runtime. The rules below come from `AGENTS.md` (Hard Rules), `docs/ops-ssh-hostkeys.md` and `docs/conventions.md`.

## Boundaries at a glance

| Boundary | Rule | Where it is enforced |
| --- | --- | --- |
| Device access | Read-only account, display/show commands only | Profiles, inventory, `AGENTS.md` |
| SSH host keys | Always verified, never bypassed | `src/aion/ssh/client.py` |
| Cockpit network | Loopback only, no `--host` flag | `src/aion/cockpit/api.py` |
| Secrets | Keys in `~/.ssh/`, settings and license gitignored | `.gitignore`, inventory |
| Runtime data | Never committed | `.gitignore` |
| Input | Strict validation, fail closed | inventory loader, config, cockpit read model |
| License | Expiry check only | `src/aion/license.py` |
| Recovery probe | Office-network probe targets come only from an operator-approved `config/recovery.yaml` (gitignored); unapproved or missing rules stop recovery before any stage | `src/aion/recovery/probe.py` |
| Outbound traffic | None at runtime | by design |

## Read-only device access

- Every device uses the `nmclaw` account in `docs/device-inventory.json`. It is a read-only account.
- Only display/show style commands are run. Configuration changes and `save` are forbidden. Tests must not send configuration commands to devices.
- A failed command never writes a backup file. A partial config is not kept as if it were a good one. See [Config backup](features/config-backup.md).
- The device list comes from the inventory file. It is not guessed or hard-coded. See [Device inventory](primitives/device-inventory.md).
- Profiles define the command tables. The basic profile is frozen. See [Profiles](primitives/profiles.md).

## SSH host key policy

The session layer is a hand-built Paramiko client. It checks the peer host key on its own Transport after `start_client` and before publickey auth. See [SSH session](systems/ssh-session.md).

| Situation | Behavior |
| --- | --- |
| Host listed, key matches | Continue |
| Host listed, key differs | Refuse with `SSHError`. Not retried. Possible man-in-the-middle |
| Host not listed | Trust on first use. Accept, append one line to `known_hosts`, log IP, port, key type and SHA256 fingerprint |

The default file is `~/.ssh/known_hosts`. `ssh.known_hosts` in `config/settings.yaml` can override it. Verification is always on and there is no switch to turn it off. If a device is re-keyed, an operator deletes that IP's line and collects again. Nobody should "fix" a mismatch by disabling checks.

`allow_legacy_algorithms` adds SHA-1 key exchange for old devices, for that connection only. It does not weaken host key checking.

## Loopback-only cockpit

`BIND_HOST` is the constant `127.0.0.1` in `src/aion/cockpit/api.py`. `serve()` raises `ValueError` for any other host. `scripts/serve_cockpit_api.py` has `--port` and `--root`, and no `--host`. Only a process on the same machine can reach the cockpit.

The server answers `GET` only. Other methods get 405. It sets `nosniff`, `X-Frame-Options: DENY`, `no-referrer` and `Content-Security-Policy: default-src 'self'` on every response. It does not serve `raw/`, `data/`, `backups/`, `reports/`, `logs/` or `temp/` as static paths. The only files it sends from `reports/` are the two named exports. See [Cockpit HTTP API](api/index.md).

## Secret handling

- SSH private keys stay in `~/.ssh/`. The inventory holds only the key file name, such as `nmclaw_rsa`. The path becomes `~/.ssh/<ssh_key>` at run time. No key material is in the repository.
- `config/settings.yaml` and `config/license.json` are gitignored. Only `config/settings.example.yaml` is committed.
- Two ignore files have different jobs (`docs/conventions.md`). Do not copy one into another.

| File | Purpose |
| --- | --- |
| `.gitignore` | Keeps runtime data, machine settings (`config/settings.yaml`, `config/license.json`, `config/recovery.yaml`), license, venv, caches and `node_modules/` out of Git. `frontend/dist` is committed |
| `.markdownlintignore` | Excludes paths from markdown lint |

## Runtime data is never committed

`raw/`, `data/`, `logs/`, `temp/`, `backups/` and `reports/` are gitignored, with only `.gitkeep` files tracked. The derived `data/cockpit.sqlite` and its sidecar files are ignored too. The data root can be moved outside the repo. See [Licensing and data root](features/licensing-and-data-root.md) and [Data retention](features/data-retention.md).

## Input validation

- The inventory is checked strictly when loaded. A bad file stops the run.
- Config values have strict types. A wrong type raises `ConfigError`, and scripts exit with code 2. One example is `license.required` which must be a boolean.
- The cockpit validates `analysis.json` strictly. A corrupt or invalid file is not trusted. The read model falls back to filesystem truth and never reports a corrupt day as healthy. See [Read model and API](systems/cockpit/read-model-and-api.md).
- API parameters are validated. Dates must be ISO, `days` must be an integer and is clamped to 1 to 90. Device ids are limited to `[A-Za-z0-9_-]`. Paths with `..` are refused.

## License is an expiry check, not authentication

`src/aion/license.py` is an offline hook. It reads `config/license.json` from the program root. When `license.required` is true, it denies a missing, illegal or expired file. It compares `expires` with the local date. By default `required` is false.

It has no signature verification, no online activation and no hardware binding. This is a design choice. Anyone who can edit the file can change the date, so do not treat it as access control. Access control is the OS account on the single machine.

## No outbound calls, no models

- Runtime code makes no external network calls apart from SSH to inventory devices on the office network.
- No model is called at runtime. Daily inspection, reports, registration and the cockpit are plain Python. See [Architecture](overview/architecture.md).
- The cockpit needs no Node and no internet. It serves a committed build.
- Collection must not run when the machine is off the office network.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/ssh/client.py` | Host key check, TOFU, legacy algorithms |
| `docs/ops-ssh-hostkeys.md` | Operator rules for `known_hosts` |
| `src/aion/cockpit/api.py` | Loopback bind, GET-only, static blocklist, security headers |
| `src/aion/license.py` | Offline expiry check |
| `.gitignore` | Runtime data and secrets exclusion |
| `docs/conventions.md` | Ignore-file roles, inventory fields |
| `AGENTS.md` | Hard Rules |
