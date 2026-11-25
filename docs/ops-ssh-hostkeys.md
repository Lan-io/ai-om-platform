# SSH host keys and legacy algorithms

Collect checks the peer host key on the **self-built Transport** after
`start_client` and **before** publickey auth. It does not use
`paramiko.SSHClient.connect` host-key policy.

## known_hosts

Default file: `~/.ssh/known_hosts`. Override with `ssh.known_hosts` in
`config/settings.yaml` (see `config/settings.example.yaml`).

| Situation | Behavior |
| --- | --- |
| Host listed, key matches | Continue |
| Host listed, key differs | Refuse (`SSHError`). Not retried. Possible MITM. |
| Host not listed | Trust-On-First-Use: accept, **append** one line, log IP/port, key type, SHA256 fingerprint |

Host-key verification is always on. There is no shipping switch to skip it.

### Pre-seed

Copy or merge OpenSSH `known_hosts` lines for each management IP (port 22 is
the bare IP; non-22 uses `[ip]:port`). First successful collect after this
change will TOFU-append any missing hosts.

### Device re-keyed (or you trust a new key after a mismatch)

1. Open `known_hosts`.
2. Delete the line(s) for that management IP (search the IP).
3. Re-run collect; TOFU writes the new key.

Do **not** “fix” a mismatch by turning verification off.

Rollback if a session-layer change locks out many devices: revert the
`src/aion/ssh/client.py` change in git; still do not disable host-key checks.

## `allow_legacy_algorithms`

- `true` (current `settings.yaml`): **this connection only** offers SHA-1 KEX
  after modern algorithms, and may disable rsa-sha2 so old RSA peers (S5720)
  can authenticate. Class-level Paramiko preferred lists are not left dirty.
- `false`: no SHA-1 KEX; rsa-sha2 stays enabled.

Per-device override: an optional inventory boolean `legacy_algorithms` on a device in
`docs/device-inventory.json` replaces the global value for that device only. Absent or
`null` keeps the global setting; any non-boolean value fails that device with an inventory
error. The global default stays `true` and no device sets the field yet. Before setting
`legacy_algorithms: false` on a real device, verify it with one approved single-device
collect.

Still pinned to `paramiko>=3.5,<4`. No Netmiko.
