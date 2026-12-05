# Progress — AI-OM-Platform

**Last Updated**: 2026-12-05
**Current Phase**: Phase 6 — Hardening, Stabilization & Packaging
**Archives** (not loaded by default; read only for a specific ticket's history):
[Phase 0–5](docs/archive/progress-phase0-5.md) ·
[Phase 6 to 2026-10-29](docs/archive/progress-phase6.md) ·
per-ticket detail is in `CHANGELOG.md` and the PR description.

This file is a status board, not a log. Update rules: `AGENTS.md` → 文档同步与写入预算.

---

## 1. Active

- **LAN-110** (Todo): residual Basic/Standard window-overlap risk — shared lock and
  recovery coordinator deployment. See §3. Blocked on an owner decision (office-network
  probe anchor + deploy approval); no code work until then.
- **LAN-111** (In Progress): daily tasks must not leave a console window that Enter could rerun.
  Reproduce with a fake `AI-OM-TEST-*` task only, then hide the window in the four registration
  snippets; exit codes and logs unchanged. Registered production tasks are not touched in this ticket.
  Audit 2026-12-04: aiom tasks use Password logon (non-interactive, no console window); owner to close or re-scope.
- **ops (no ticket yet)**: collector move gw → aiom (Windows Server 2022 VM). Cut over 2026-11-24 (phase C):
  gw's four tasks Disabled (kept online for rollback, reachable via `ssh gw` → `ssh aiom`); aiom tasks enabled under non-admin `aiomsvc`. Cockpit on
  `https://172.16.18.246/` behind the gate. Runbook: `docs/ops-migrate-gw-to-vm.md`. Next: phase D decision (gw retire).
- **Queued**: Phase 7 LAN-75–78 wait for Phase 6.

## 2. Recently Done (one line each; detail in `CHANGELOG.md`)

| Ticket | Main commit | PR | Summary |
| --- | --- | --- | --- |
| LAN-173 | — | #163 | `raw/` and `backups/` keep rendered column spaces; `_clean_output` only `rstrip`s each line. Live single-device check not run. |
| LAN-172 | `c1ca6c8` | #159, #160 | Post-rebuild review fixes (cockpit index, /wall, gate, publish, date picker, SSH, report, CLI) + 5-min silent refresh, OSPF up-state = recovery; live on aiom + cloud (2026-12-05) |
| docs + test | — | #158 | AGENTS.md rule fixes from the 2026-12-05 audit: aiom deployment text, ntc-templates reason, read-only command whitelist test, cloud demo red lines in Hard Rules |
| LAN-168 | `1e486ee` | — | 夜巡 round 2 closed: LAN-169 + LAN-170 + LAN-171 live on aiom + cloud; owner logged in on both (2026-12-04) |
| LAN-171 | `1e486ee` | #154, #155 | 夜巡 login page rebuild (direction A 巡轨): self-contained zero-script gate page, clock-only time phases, aiom 503 page |
| LAN-170 | `9f8fa18` | #151, #152, #153 | `05 配置备份` month calendar + gated as-stored `.cfg` download (`aionweb` read-only on `backups/`); 系统架构 → 06 |
| LAN-169 | `cc4d738` | #148, #149 | Calendar date picker (day/month modes) + gate-conditional logout (`X-Aion-Gate`); rail layout fix (lock under KEYS, compact logout in foot bar, `ac1fb28`) |
| LAN-158 | `0caa7c9` | #140, #141, #146 | Latest-only: aiom at main; cloud `:443` via `publish_demo.py`, `:8443` v3 retired, daily health check (`aion-hc`) |
| LAN-167 | `18c33b9` | #138 | Daily report display title 「拂晓简报」 (title, header, sub-mark, footer sign-off); filenames unchanged |
| LAN-163 | `1e25a38` | #139 | 夜巡 gate page `--mode prod/demo` (dark inline SVG, zero script), aiom 503 page + `--mode prod` task, sanitized footer `© 夜巡` |
| LAN-165 | `f8946c7` | #137 | 夜巡 presentation mode `/wall`: fixed 1920×1080 5-scene stage, presenter/URL lock sync, runtime overflow guards |
| LAN-166 | `4835a69` | #133–#136 | 夜巡 workbench hardening: 56px rail & zero-waterfall shell, overview redesign & unified risk counts, 9-col Fleet/Risks/DeviceDrawer, Device reorder & secondary page closeout |
| LAN-164 | `97bffd3` | #131 | 夜巡 brand foundation: mark + SVG wordmarks, Noto Serif SC / Yexun Mono offline subsets, dark-only palette, 拂晓简报 copy |
| fix (audit) | `75a16ec` | #123 | Cockpit `CODE_LABEL` sync + regression test, nginx `proxy_hide_header` dedup, Device/Gantt/Chart fixes, `test_data_root` macOS fix |
| security | — | #121 | 2026-11-20 review fixes: backup-summary secret redaction, `bar_svg` escaping, per-device `legacy_algorithms` |
| ops + chore | `4315a82` | #120 | Collector move gw → aiom (runbook, `deploy/aiom/`); Droid (Factory.ai) dropped: `droid-wiki/`, `droid.yml` and all references removed |
| LAN-160 | `bef52e2` | #118 | Cockpit v3 polish + `05 系统架构` module; `:8443` v3 preview behind the same gate |
| LAN-157 | `d1a21e2` | #115 | H3C S5120 / S5130S alarm registered as confirmed unsupported; post-merge review fixes |
| LAN-159 | `4bc57fb` | #114 | Healthy-device rate + per-device score replace the summed health score |
| LAN-156 | `e3c0980` | #109 | Public cloud demo behind an access-code gate; sanitizer log-account / owner-footer gaps |
| LAN-152 | — | — | Parser/profile architecture ADR; implemented as LAN-153/154; post-collection check passed |
| chore | — | — | Markdown lint: one config + ignore list, no line-length rule, maintained docs at 0, CI gate |
| chore | `26583ec` | #106 | Dev env: `.gitattributes`, ASCII `.ps1` guard, pyright covers `scripts/`, encoding rules |
| LAN-155 | `1392cbc` | #105 | Cockpit rebuilt at `/`; old workbench removed; sanitized demo datasets |
| LAN-154 | `ecf063f` (+`ce14222`) | #100, #101 | Planned command table into `plugin.parse`; reverse name derivation removed |
| LAN-153 | `bbd52fb` | #99 | Import boundary test; `plumbed_sections` in `VendorPlugin` |
| LAN-151 | `8ac01d4` | #94 | CI runs pytest/pyright from a workspace `.venv` |
| LAN-150 | `db79593` | #92 | CI on push/PR (`windows-latest`, long-form TEMP) |
| LAN-149 | `0f6a474` | #90 | Series-scoped standard command (USG9560 temperature); H3C alarm header parsing |
| LAN-148 | `38208d9` | — | Huawei USG9560 / AC6005 environment tables |
| LAN-147 | `d007dd5` | #87 | Remaining H3C environment tables |
| LAN-146 | `5396e60` | #86 | Per-port Down counts in grouped port-down rows |
| LAN-144 | `d9f8610` | #80 | DPtech backup false diffs; H3C legend counts |
| LAN-143 | docs | — | Ops notes: `StartWhenAvailable` is not ordered recovery |
| LAN-142 | — | — | Recovery preflight: `READY_FOR_OPERATOR_DECISION` (not a deploy approval) |
| LAN-132 | `ad25ff4` | #66 | Pager and prompt judged on the visible screen |

Keep at most ~20 rows. Move older rows to the archive.

## 3. Production State & Standing Prohibitions

These hold until an explicit owner decision changes them.

- Daily chain: basic 02:30 → standard 03:30 → report 04:00 → registration 04:15
  (Windows Task Scheduler). `StartWhenAvailable` is set; it is **not** ordered
  catch-up. Do not add `EndBoundary`.
- The four wrappers take `temp/recovery/pipeline.lock`; a conflict exits 3 and
  **skips** the stage (no queueing).
- Recovery coordinator (LAN-130) is on main but **not registered**.
  `config/recovery.yaml` does not exist; the example is `approved: false`.
  LAN-142 found no safe office-network anchor.
- Never re-collect a past date. Do not backfill 2026-10-15. A historical report is
  rebuilt with `generate_daily_report.py` from data already on disk.
- Pending owner decision: report-only regeneration for 2026-10-08 (no re-collection).
- dev-14 / dev-15 FAN1 fault is known and reported (no spare parts, 2026-11-01). The daily P1
  `env_fan_fault` stays by design; do not suppress or special-case it.
- LAN-132 reader tests are synthetic; they do not prove the live dev-05 pager miss is gone.
- Cloud demo security red lines (sanitized output only, LAN-156 gate, `127.0.0.1` bind, gate code never in a file)
  moved to `AGENTS.md` Hard Rules on 2026-12-05.
- aiom is the only collector since 2026-11-24. Never re-enable gw's `AI-OM-*` tasks while aiom's are enabled
  (rollback = aiom `register_aiom_tasks.ps1 -Disable` + move keys off, then enable gw).
- aiom holds no GitHub credentials; code reaches it only by `git push` from the dev machine (`main` only for
  `C:\ai-om-platform`). Its cockpit runs as `AION-web-*` startup tasks (owner decision 2026-11-20), never `0.0.0.0`
  for the Python services.
- Branch `wip/lan-162-tactical` is an archive of the superseded LAN-162 tactical draft: salvage from it, never merge it.

## 4. Pitfalls (keep short; one line each)

- Collect passes only ok outputs to parsers. Every parser section must declare its
  `inputs`, or command failures stay silent.
- Wire every new parsed field into `load_day` / risk, or it is dead signal.
- `plugin.parse(commands=...)` is the **planned** table, not the execution result.
  An H3C table with no `alarms` rows is an empty chain: unevaluated, one
  `command_failed` hint in `load_day`, never a fallback to `H3C_ALARM_CANDIDATES`.
- Import boundaries (`tests/test_import_boundaries.py`): `aion.parsers.*` must not
  import `profiles` / `vendors` / `collect` / `ssh`; root `aion` imports no `aion.*`.
  Allowed long-term edges: `profiles.basic|standard → vendors`, `config → thresholds`.
- `day_index.risk_total` counts devices with a P0–P3 rollup, not risk rows.
- Use local `date.today()` (via `_local_today`), not UTC, for the business day.
  Tests patch `_local_today`.
- A same-day production rerun overwrites that day's `raw/` `data/` `reports/`
  `backups/`. Copy and hash first.
- Wrapper lock tests must copy `run_basic_all.ps1` + `_pipeline_lock.ps1` into a temp
  repo. Holding the source-tree `pipeline.lock` can make a real daily stage exit 3.
- Do not widen `_SCAN_WINDOW` to hide an erased pager; render the visible screen.
- `display health` on Huawei USG9560 is CPU/memory, not a temperature source.
- CI runs on `windows-latest` only: recovery lock tests use kernel32.
- Task Scheduler runs wrappers with `powershell.exe` 5.1: a `.ps1` must be ASCII or UTF-8 with BOM.
- Demo sanitizer must cover free-text identifiers too (log login names, report footer); spot-check output.
- Server 2022: the built-in OpenSSH.Server capability shares the `sshd` service name with the MSI build; a CU
  reboot can wipe the MSI service. Keep only the MSI build. OpenSSH 10.x rejects `GSSAPIAuthentication`: run `sshd -t`.
- aiom: S4U registration for another local account is refused; tasks use Password logon via `deploy/aiom/` scripts.
- Fleet health is the healthy-device rate (`aion.health`); never sum deductions across devices again.
- Cloud demo port 22 is ufw `LIMIT` (6 new connections / 30 s): reuse one SSH connection (ControlMaster), as `publish_demo.py` does.
- The cockpit resolves its data root once at start-up: after switching `current`, restart `aion-cockpit`.
- ZeroTier to aiom down: jump via gw to `172.16.18.246` with `HostKeyAlias=10.111.106.192` (strict check); `publish_demo.py --aiom-host` takes the alias.

## 5. Open Follow-ups (not tickets yet)

- LAN-173 live check still needs an owner device list: one enabled device per vendor, read-only `--device-id` basic then standard. No `--all`, no historical re-collect.
- LAN-125: devices an interrupted batch never reached have no row status (needs
  inventory-based eligibility); single-device rerun vs summary (B7); trend `resolved`
  when today's source failed (B6); `alarm_text` power/fan "failed" keywords (B5);
  S12700E fan and Huawei `NotSupply` semantics (need live raw / ops decision).
- Cockpit acceptance skill: `verify-cockpit` (LAN-67 contract) was removed with the old
  workbench in LAN-155; open a ticket if a skill for the new pages is wanted.
- Demo: `registration.xlsx` is withheld (binary, not sanitized); a sanitized workbook needs openpyxl
  rewriting and its own ticket. Tile board on very wide screens still groups by role row.
- Cloud host (shared with `aqunta-demo`): 108 pending Ubuntu security updates on 2026-12-04, 47 days uptime; patch + reboot needs an owner window.
- Security review 2026-11-20 (accepted / open): `react-router-dom` 6.30.6 backslash open-redirect advisories need v7 (major bump, own ticket); per-device `legacy_algorithms: false` needs one approved single-device real check before any inventory flip.
