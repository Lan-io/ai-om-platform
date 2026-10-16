# Dead ends

Active contributors: LanPZ, Lan-io

## Purpose

This page lists paths that look abandoned. Each row says what was verified and what was not. Nothing here is a deletion order. For background on why some of these exist, see [design decisions](../background/design-decisions.md) and [pitfalls](../background/pitfalls.md).

## Findings

| Item | Status | Evidence | Suggested action |
| --- | --- | --- | --- |
| `topology/` | Verified empty | Contains only `.gitkeep`. `PROJECT.md` line 24 says the cockpit does "not include topology drawing". `AGENTS.md` says topology left the current scope. | Remove the directory, or keep it if a later phase is planned. Check `docs/conventions.md` for layout mentions first. |
| `dashboard/` | Verified empty | Contains only `.gitkeep`. `CHANGELOG.md` line 153 records "Revoked obsolete LAN-45/LAN-46 prototype via LAN-47". The cockpit now lives in `frontend/` and `src/aion/cockpit/`. | Remove the directory. |
| `scripts/cloud-agent-install.sh` | Appears unused | `rg` finds the name only inside the script itself (its own log lines). `.devin/config.json` does not call it. It was added in commit `704576d` ("Add Cloud Agent environment configuration for Python dev setup (#2)"). It uses `.venv/bin/` paths, which do not exist on the Windows deployment. | Verify no external cloud-agent setup still points at it, then delete. Whether it ties to the abandoned platform-server design was not verified. It looks like a Linux dev-sandbox helper. |
| `ssh.private_key_path` setting | Deprecated, still present | `docs/conventions.md` line 103 calls it deprecated. `src/aion/config.py` lines 147-149 keep an empty default with the comment "ignored by collectors". Collectors take the key from `resolve_device_ssh_key(device)` in `src/aion/collect.py`. | Keep for now so old YAML files still merge. Remove once no deployed `config/settings.yaml` sets it. |
| `scripts/probe_*_standard.py` | Not checked for use | Four probe scripts pass `private_key_path` to the SSH client. They are manual live-validation tools. | Needs verification before any change. |

## Not dead on purpose

| Item | Why it stays |
| --- | --- |
| `scripts/collect_basic.py` | A compatibility wrapper. It prints a warning and forwards to the unified entrypoint with `--profile basic`. `docs/conventions.md` line 153 documents it, and scheduled tasks may still call it. |
| `deep` profile | A documented placeholder. `docs/profiles.md` says "占位，不实现" (placeholder, not implemented). Keep it so the profile name stays reserved. |
| `private_key_path` argument in `src/aion/ssh/client.py` | Still the live parameter of the SSH client. Only the settings key is deprecated. See [SSH session](../systems/ssh-session.md). |

## Related

- [Open follow-ups](todos-and-fixmes.md)
- [Cleanup opportunities index](index.md)
