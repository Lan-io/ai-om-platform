# Fun facts

Small things in the repo that are odd, a little surprising, or just good stories. For the longer history, see [lore](lore.md). For counts and sizes, see [by the numbers](by-the-numbers.md).

## One dependency pin carries a whole story

`requirements.txt` opens with a three-line comment before the first package:

```text
# Paramiko 4.0 removed SHA-1 KEX (diffie-hellman-group14-sha1 etc.).
# Many access switches (e.g. Huawei S5720) only offer those algorithms,
# so pin to 3.x until device SSH stacks are upgraded.
paramiko>=3.5,<4
```

The pin is there because some switches in the fleet are old. They only speak SHA-1 key exchange, and newer Paramiko will not.

The client in `src/aion/ssh/client.py` keeps the workaround narrow. It defines `_LEGACY_KEX` and `_LEGACY_KEY_TYPES` (`ssh-rsa`), and `apply_ssh_algorithm_policy` appends them after the modern algorithms. Only the legacy path disables `rsa-sha2-*` so old RSA peers can authenticate. The docstring says it never assigns `paramiko.Transport` class-level `_preferred_*` attributes. Each connection gets its own policy.

More in [SSH session](systems/ssh-session.md) and [dependency freshness](cleanup-opportunities/dependency-freshness.md).

## The biggest files are tests

By byte size, the three largest Python files in `src/` and `tests/` are:

| File | Size |
| --- | --- |
| `tests/test_lan123_regression.py` | about 76 KB |
| `tests/test_daily_report.py` | about 76 KB |
| `tests/test_lan125_regression.py` | about 59 KB |

The largest production file is `src/aion/ssh/client.py` at about 37 KB. The regression suites are twice its size.

A search for `TODO`, `FIXME` and `HACK` under `src/` finds nothing. Loose ends go into numbered follow-ups in `PROGRESS.md` instead. The F-4 note, for example, lists the exact switch models (S9810, S5120, AC6005, USG9560, S5130S) whose environment output is still unparsed. The code emits an `environment_unparsed` warning for them on purpose.

## A web server made of nothing much

The cockpit UI is a React and TypeScript app. The server behind it is Python's standard library: `api.py` imports `ThreadingHTTPServer` from `http.server` and builds it on `(BIND_HOST, port)`.

`BIND_HOST` is the constant `"127.0.0.1"`. The CLI help in `src/aion/cockpit/serve.py` says the port can change, but "host is always 127.0.0.1". There is no host option to forget to lock down.

The built frontend is committed too. `git ls-files frontend/dist` lists three files: `index.html`, one JS bundle and one CSS file. `docs/conventions.md` explains why: the collector machine pulls code, uses the `.venv` and starts the cockpit. It never installs Node or runs npm. See [architecture](overview/architecture.md).

## Ghost directories

`topology/` and `dashboard/` sit at the repo root and each holds a single `.gitkeep`. Topology was removed from project scope. The dashboard is the leftover of a first prototype: the changelog records "Revoked obsolete LAN-45/LAN-46 prototype via LAN-47". The React cockpit replaced it later.
