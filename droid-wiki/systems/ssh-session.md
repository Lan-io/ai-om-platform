# SSH session layer

Active contributors: LanPZ, Lan-io

## Purpose

`src/aion/ssh/client.py` is the project's own Paramiko-based client. It opens an interactive shell on a network device, runs read-only commands, handles vendor paging, and returns cleaned text. Netmiko is deliberately not used. The three vendors (Huawei, H3C, DPtech) differ too much in prompts, paging and legacy crypto for a generic library.

The layer knows nothing about vendors, profiles or file layout. It receives a host, user, key path and timeouts, and it exposes `run(command)`. Orchestration lives in [collection](collection.md). Command tables live in the [vendor registry](vendor-registry.md). The wider data flow is in the [architecture overview](../overview/architecture.md).

## Directory layout

| Path | Role |
| --- | --- |
| `src/aion/ssh/__init__.py` | Re-exports `SSHClient` and `SSHError` only. |
| `src/aion/ssh/client.py` | Everything else: errors, host key check, algorithm policy, auth, read loop, output cleanup (about 1,200 lines of logic). |
| `src/aion/cli_reject.py` | Shared CLI reject phrases, used by both this layer and collect. |
| `tests/test_ssh_client.py` | Unit tests with fake channels and a fake clock. |

## Key abstractions

| Name | File | Description |
| --- | --- | --- |
| `SSHClient` | `src/aion/ssh/client.py` | Context-manager session: `connect()`, `run()`, `close()`. |
| `SSHError` | `src/aion/ssh/client.py` | Base failure. Carries optional `partial` text on idle timeout. |
| `HostKeyMismatchError` | `src/aion/ssh/client.py` | Subclass raised on a known_hosts mismatch. Never retried. |
| `verify_host_key` | `src/aion/ssh/client.py` | Returns `"match"` or `"tofu"`, or raises on mismatch. |
| `apply_ssh_algorithm_policy` | `src/aion/ssh/client.py` | Sets KEX, key types and disabled algorithms on one Transport instance. |
| `_TwoStepPublicKeyAuth` | `src/aion/ssh/client.py` | Probe-then-sign publickey handler for `HUAWEI-1.5` servers. |
| `_read_until_prompt` | `src/aion/ssh/client.py` | The read loop: prompt detection, paging, idle timeout. |
| `_recv_advances_body` | `src/aion/ssh/client.py` | Decides whether a received chunk refreshes the idle timer. |
| `CLI_REJECT_PHRASES` | `src/aion/cli_reject.py` | Phrases that mark a short body as a rejected command. |

## How it works

### Session flow

```mermaid
sequenceDiagram
    participant C as collect
    participant S as SSHClient
    participant D as Device
    C->>S: SSHClient(**kwargs) / connect()
    S->>D: TCP connect, SSH handshake (legacy KEX allowed)
    S->>S: verify_host_key (match / TOFU / reject)
    S->>D: publickey auth (two-step if HUAWEI-1.5)
    S->>D: open PTY (vt100, 200x50), invoke_shell
    S->>D: paging disable (screen-length ...)
    C->>S: run(command, timeout)
    S->>D: send command bytes
    D-->>S: output chunks (More pages answered with space)
    S-->>C: cleaned output, or SSHError(partial)
    C->>C: write raw/ file
```

### Connection and authentication

`SSHClient.connect()` loops up to `max_retries` times and calls `_connect_once()`. Only network-class failures are retried (TCP timeout, banner or EOF, transient `OSError`, handshake `SSHException`). Authentication failures, a missing or unloadable key, and host key problems stop after one attempt, to avoid AAA lockout. The classification is in `_is_retryable_connect_error`. Failure is reported as one `SSHError` that chains the last cause.

The private key comes from the per-device `ssh_key` field in `docs/device-inventory.json`. `resolve_device_ssh_key` in `src/aion/inventory.py` turns the filename into a path under `~/.ssh/`, and collect passes it as `private_key_path`. `_load_pkey` tries Ed25519, ECDSA, RSA, then DSS. `look_for_keys` and `allow_agent` default to false.

Settings drive the rest. `_ssh_client_kwargs` in `src/aion/collect.py` maps the `ssh` block of settings to constructor arguments: connect, banner, auth and command timeouts, `max_retries`, `retry_interval`, `max_more_pages`, `allow_legacy_algorithms` and the known_hosts path (default `~/.ssh/known_hosts`, from `src/aion/config.py`).

Auth has two paths:

- Default: `transport.auth_publickey`. If that raises `AuthenticationException`, the client closes the transport, reconnects, and retries with the two-step handler.
- When the remote banner contains `HUAWEI-1.5`, it goes straight to the two-step handler. Old Huawei SSH accepts a signed-only request but never replies. `_TwoStepPublicKeyAuth` sends an unsigned probe, waits for PK_OK, then sends the signed request.

After auth the client sets a 30 second keepalive, opens a PTY (`vt100`, width 200, height 50) and a shell with a 1 second channel timeout. It then reads to the first prompt and tries `screen-length 0 temporary` and `screen-length disable` in turn. A rejected attempt (`paging_disable_rejected`) only moves to the next command. DPtech has no equivalent, so it relies on More handling.

### Host key policy

```mermaid
stateDiagram-v2
    [*] --> Handshake
    Handshake --> Lookup: server key received
    Lookup --> Match: stored key equals presented key
    Lookup --> Mismatch: host listed, key differs
    Lookup --> TOFU: host not listed
    Match --> Authenticate
    TOFU --> Authenticate: append one line, log warning
    Mismatch --> [*]: HostKeyMismatchError, no retry
    Authenticate --> [*]
```

The check runs right after `start_client`, before any authentication, in `_open_transport`. Lookup uses `[host]:port` first when the port is not 22. On first use the key is appended to known_hosts as one line, without rewriting the file, and a warning is logged. A mismatch raises `HostKeyMismatchError` with the key type, fingerprint and a hint to delete the old line if the device was re-keyed. If appending fails, the connection fails as well. There is no setting that skips this check. See [security](../security.md) and `docs/ops-ssh-hostkeys.md`.

### Legacy algorithms

Old Huawei S5720 access switches offer only SHA-1 key exchange. Paramiko 4 removed it, which is why `requirements` pin `paramiko>=3.5,<4`. With `allow_legacy_algorithms` true (the default), `apply_ssh_algorithm_policy` appends `diffie-hellman-group14-sha1`, `diffie-hellman-group-exchange-sha1` and `diffie-hellman-group1-sha1` after the modern list. It also appends `ssh-rsa` to key types and disables `rsa-sha2-512` and `rsa-sha2-256` for that connection so classic RSA auth works.

One correction to a common assumption: the code does not write `cast(Any, paramiko.Transport)._preferred_kex`. It changes `get_security_options()` on the Transport instance, and the docstring says it never assigns class-level `_preferred_*` attributes. `cast(Any, ...)` is used elsewhere in the file for untyped Paramiko internals (the two-step auth handler and `client._transport`). A test (`test_legacy_enabled_connect_path_restores_class_preferences`) checks that class state is untouched. With the setting false, no SHA-1 KEX is offered.

### The read loop

`run()` drains stale bytes, sends the command with a trailing newline through `_send_bytes` (retries on `socket.timeout` up to 10 seconds), then calls `_read_until_prompt`. Details:

- **Decoding.** One incremental UTF-8 decoder lives for the session, so a multibyte character split across recvs is not damaged. CRLF is normalized and NUL removed.
- **Prompt detection.** `_terminal_visible` applies backspace, DEL, CR, and CSI cursor motion before the check. The read loop keeps that screen and applies only the new chunk. A quiet poll reuses the cached tail and the last non-empty line. A prompt (`<host>`, `[host]`, `host#`, `host>`) is that last line. It counts when no More marker is still visible, no data is waiting, and 0.15 seconds have passed. The 512-character window is only for the active-pager regex, not for this line check.
- **Paging.** A marker is active only when it remains on the visible screen and only whitespace follows it. `_paging_more_span` matches Huawei/H3C `---- More ----` and DPtech `--More(CTRL+C break)--` inside the last 512 visible characters. Body text that merely contains `More` is left alone. An erased pager (backspaces, spaces, then a redrawn prompt) is not active and does not get a space. On an active match the loop removes it and sends a space. Bytes already queued are read before that decision. After more than `max_more_pages` (default 5000) it raises. For DPtech, which can go quiet after clearing the prompt, the loop sends an extra space after 0.6 seconds of silence.
- **Idle timeout.** The timeout is idle-based, not wall-clock. `_recv_advances_body` returns true only if a chunk still holds body bytes after removing CSI and other ESC sequences, C0 controls, DEL, spaces, and bytes erased by a backspace in the same chunk. Only then is the timer refreshed. The same deadline is checked while already-ready chunks are drained, so a stream of control-only echoes cannot hold the read open. The page-continue space and its echo no longer extend the wait. The only paging event that refreshes the timer is the loop's own space send. There is no minimum byte count and no size cap.
- **Timeout value.** `run(timeout=None)` uses `command_timeout`. Collect passes `config_command_timeout` (default 300 seconds, `_config_command_timeout` in `src/aion/collect.py`) for config commands and for names in the profile's `long_timeout_names`.
- **Cleanup.** `_clean_output` renders the same screen, then strips a tail More marker, ANSI sequences, the echoed command (including lines wrapped near PTY width 200), and a trailing prompt. Whitespace-only lines after a redrawn prompt do not keep that prompt in the command text.

### Reject phrases

`src/aion/cli_reject.py` holds `CLI_REJECT_PHRASES` (for example `unrecognized command`, `invalid input`, `wrong parameter`). `cli_rejected_message` only fires when the output is 800 characters or shorter, so a real config that mentions these words is not flagged. Collect uses it after `run()` to mark a command `ok=false`. The paging-disable check uses a broader set including bare `invalid`, so a wrong-vendor attempt skips quietly and never kills the session.

### Idle-timeout partial buffer

On idle timeout `_read_until_prompt` raises `SSHError` with `partial` set to everything read so far. Other errors leave `partial` as `None`. In `_run_one_command` (`src/aion/collect.py`), `_idle_timeout_raw` caps the fragment at 65536 UTF-8 bytes (`_IDLE_TIMEOUT_RAW_CAP_BYTES`), dropping a split character at the cut. The raw file then contains the fragment, an optional `[collect truncated] kept N of M bytes` line, and a `[collect error]` line. `CommandResult.bytes` counts the fragment only, not the error line. Failed output is never written to `backups/`.

## Integration points

- [Collection](collection.md): `_collect_profile` builds `SSHClient(**kwargs)` in a `with` block and calls `client.run` per command. An `SSHError` outside a single command becomes a failed meta (exit hint 1).
- `src/aion/inventory.py`: key filename resolution.
- `src/aion/config.py`: SSH settings validation and defaults.
- `src/aion/cli_reject.py`: shared by collect and the client.
- Troubleshooting steps are in [debugging](../how-to-contribute/debugging.md).

## Entry points for modification

- New paging marker: `_MORE_RE` and `_paging_more_span`, reached after `_terminal_visible`. Add a case to `TestSessionLayerP2`.
- New prompt shape: `_PROMPT_RE`, `_is_prompt_line`, `_looks_like_prompt`.
- Idle-timer behavior: `_recv_advances_body`. Keep paging echo from refreshing the timer.
- Algorithm policy: `_LEGACY_KEX`, `apply_ssh_algorithm_policy`. Do not bypass host key verification or touch Transport class attributes.
- Reject phrases: `src/aion/cli_reject.py`. Keep the collect set narrow.
- Regression scope for any change here: `tests/test_ssh_client.py` and `tests/test_lan132_pager.py`.

## Key source files

| File | Purpose |
| --- | --- |
| `src/aion/ssh/client.py` | SSH client, host key check, auth, read loop. |
| `src/aion/ssh/__init__.py` | Public exports. |
| `src/aion/cli_reject.py` | Reject phrases and paging-disable tokens. |
| `src/aion/collect.py` | Client construction, timeouts, partial buffer capture. |
| `src/aion/inventory.py` | `resolve_device_ssh_key`. |
| `src/aion/config.py` | SSH settings defaults and known_hosts path. |
| `docs/ops-ssh-hostkeys.md` | Operator notes on host keys and legacy SSH. |
| `tests/test_ssh_client.py` | Session-layer tests. |
