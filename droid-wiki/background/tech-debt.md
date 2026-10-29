# Tech debt

What is worth tidying, and what only looks dead. `src/` has no `TODO` / `FIXME` / `HACK` markers: open work is tracked in `PROGRESS.md` § 5 and Linear, which are authoritative. Line counts as of 2026-10-29.

## Open follow-ups (summary)

| Area | Item |
| --- | --- |
| Scoring | `alarm_max_severity` is loaded but unused by scoring |
| Cockpit copy | P1 shown as 中风险 while the report says HIGH |
| Batch eligibility | A device an interrupted batch never reached has no row status; needs inventory-based eligibility |
| Trends | A single-device rerun is not reflected when a summary row exists; `resolved` is set even when today's source failed |
| Alarm text | Power/fan "failed" keyword levels need a decision |
| Parser semantics | S12700E fan fault and Huawei `NotSupply` need live raw output or an ops decision |
| H3C alarms | Five devices on S5120-EI / S5120-SI / S5130S releases stay unevaluated (no valid fallback command) |
| Ops | Physical check of a suspected FAN1 fault on two devices |

## Complexity hotspots

| File | Lines | Why it grew | Advice |
| --- | ---: | --- | --- |
| `ssh/client.py` | 1,217 | Host keys, legacy algorithms, two-step auth, visible-screen reader, cleanup | Split along host-key policy / shell I/O / key loading, behind `test_ssh_client.py` and `test_lan132_pager.py` |
| `analysis/load_day.py` | 1,002 | Merges summary, meta, sections, warnings; alarm-chain warning wording | Cautious: many rules depend on its order. Section-warning helpers could move to their own module |
| `parsers/h3c_standard.py` | 951 | Many Comware layouts for power, fans, temperature, alarm tables | Split by section only with fixtures in place |
| `collect.py` | 894 | Lifecycle, batch, meta, partial buffers | Could separate batch/summary from single-device collection |
| `cockpit/read_model.py` | 847 | Overview, day, history and device views | Split by view; keep status mapping shared |
| `analysis/risk_engine.py` | 696 | Rules, roster, charts | Keep together while rules still change |
| `cockpit/index.py` | 693 | Schema, migration, corruption handling, rebuild | Low priority |

The largest files overall are per-ticket regression tests (`test_lan149_regression.py` 1,829 lines, `test_lan123_regression.py` 1,678, `test_daily_report.py` 1,652). They are deliberate contract locks; regrouping them by feature without changing assertions is the safest refactor with no runtime risk.

## Looks dead, is not

| Item | Status |
| --- | --- |
| `ssh.private_key_path` setting | Deprecated and ignored by collection (keys come from each device's `ssh_key`). Kept so old YAML still merges |
| `private_key_path` argument of `SSHClient` | Live; collect passes the resolved per-device key |
| `scripts/probe_*_standard.py` | Manual, read-only command probes for new profile entries; not on any runtime path |
| `scripts/collect_basic.py` | Compatibility wrapper for `--profile basic` |
| `deep` profile | Documented placeholder reserving the name |
| `meta.json`, `summary.json` | Last-run copies kept for compatibility; readers use the `_<profile>` files |

## Dependency hygiene

- Four runtime pins, reviewed by hand; no Dependabot or similar.
- `PyYAML>=6.0` has no upper bound, unlike the others.
- The paramiko `<4` cap stays until the oldest devices offer non-SHA-1 key exchange.
- Frontend uses caret ranges with a committed `package-lock.json`; it matters only on a development machine.

Details: [Dependencies](../reference/dependencies.md).
