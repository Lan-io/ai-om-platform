"""Reusable SSH client with timeout, retry, and Huawei/H3C/DPtech paging support."""

from __future__ import annotations

import re
import socket
import time
from pathlib import Path
from typing import Any, Callable, cast

import paramiko


class SSHError(Exception):
    """SSH connection or command execution failure."""


# Paging prompts across vendors (optional ANSI / trailing spaces / NUL already stripped):
#   Huawei/H3C: "---- More ----"
#   DPtech Conplat: "--More(CTRL+C break)--"
_MORE_RE = re.compile(
    r"-{2,}\s*More(?:\s*-{2,}|\s*\([^)]*\)\s*-{0,2})",
    re.IGNORECASE,
)
# Typical VRP/Comware prompts: <hostname>  [hostname]  hostname#  hostname>
_PROMPT_RE = re.compile(
    r"(?:^|\n)\s*(?:<[^>\r\n]+>|\[[^\]\r\n]+\])\s*$",
    re.MULTILINE,
)

# Session-local paging disable (read-only; does not save config).
# Huawei: screen-length 0 temporary
# H3C Comware: screen-length disable
_DISABLE_PAGING_COMMANDS = (
    "screen-length 0 temporary",
    "screen-length disable",
)

# Older Huawei switches (e.g. S5720) only offer these KEX algorithms.
# Prefer group14-sha1 first when re-enabling (widely implemented in Paramiko 3.x).
# Note: Paramiko 5 removed SHA-1 KEX entirely — project pins paramiko>=3.5,<4.
_LEGACY_KEX = (
    "diffie-hellman-group14-sha1",
    "diffie-hellman-group-exchange-sha1",
    "diffie-hellman-group1-sha1",
)
_LEGACY_KEY_TYPES = ("ssh-rsa",)


def _ensure_legacy_ssh_preferences() -> None:
    """
    Ensure Paramiko will offer legacy KEX / host-key algorithms.

    Clearing disabled_algorithms alone is not enough: algorithms missing from
    Transport preferred lists are never proposed to the peer.
    """
    transport_cls = cast(Any, paramiko.Transport)
    available_kex = set(getattr(transport_cls, "_kex_info", {}) or {})

    preferred_kex_current = list(getattr(transport_cls, "_preferred_kex", ()))
    # Build final preferred KEX list without mutating a possibly strictly typed list
    prepend_kex: list[str] = []
    for algo in _LEGACY_KEX:
        if algo in available_kex and algo not in preferred_kex_current:
            prepend_kex.append(algo)
        # Do not advertise KEX names that this paramiko build cannot implement.
    transport_cls._preferred_kex = tuple(prepend_kex + preferred_kex_current)

    preferred_keys_current = list(getattr(transport_cls, "_preferred_keys", ()))
    # Add legacy key types if missing
    new_keys: list[str] = [k for k in _LEGACY_KEY_TYPES if k not in preferred_keys_current]
    transport_cls._preferred_keys = tuple(preferred_keys_current + new_keys)


class SSHClient:
    """
    Paramiko-based interactive SSH session for network devices.

    - Public key authentication
    - Connect timeout + retries
    - Auto-handles Huawei/H3C '---- More ----' and DPtech '--More(...)--' by sending space
    - Tries session-local paging disable (Huawei + H3C command variants; DPtech has none)
    - After a More page, may nudge with an extra space if the peer stalls (DPtech)
    - Strips More lines from returned output
    """

    def __init__(
        self,
        host: str,
        username: str,
        *,
        port: int = 22,
        private_key_path: Path | None = None,
        connect_timeout: float = 20,
        banner_timeout: float = 20,
        auth_timeout: float = 20,
        command_timeout: float = 60,
        max_retries: int = 3,
        retry_interval: float = 2,
        max_more_pages: int = 5000,
        look_for_keys: bool = False,
        allow_agent: bool = False,
        allow_legacy_algorithms: bool = True,
    ) -> None:
        self.host = host
        self.username = username
        self.port = port
        self.private_key_path = private_key_path
        self.connect_timeout = connect_timeout
        self.banner_timeout = banner_timeout
        self.auth_timeout = auth_timeout
        self.command_timeout = command_timeout
        self.max_retries = max(1, int(max_retries))
        self.retry_interval = retry_interval
        self.max_more_pages = max_more_pages
        self.look_for_keys = look_for_keys
        self.allow_agent = allow_agent
        self.allow_legacy_algorithms = allow_legacy_algorithms

        self._client: paramiko.SSHClient | None = None
        self._channel: paramiko.Channel | None = None
        self._recv_buffer = ""

    def __enter__(self) -> "SSHClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def connect(self) -> None:
        """Connect with retries. Raises SSHError on final failure."""
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                self._connect_once()
                return
            except Exception as exc:  # noqa: BLE001 — normalize to SSHError
                last_error = exc
                self.close()
                if attempt < self.max_retries:
                    time.sleep(self.retry_interval)
        raise SSHError(
            f"SSH connect failed after {self.max_retries} attempt(s) "
            f"to {self.username}@{self.host}:{self.port}: {last_error}"
        ) from last_error

    def _load_pkey(self) -> paramiko.PKey:
        if not self.private_key_path:
            raise SSHError(
                "No SSH private key configured. Each device must set "
                "ssh_key (filename under ~/.ssh/) in docs/device-inventory.json."
            )
        key_path = Path(self.private_key_path)
        if not key_path.is_file():
            raise SSHError(f"SSH private key not found: {key_path}")

        loaders: list[Callable[[str], paramiko.PKey]] = [
            paramiko.Ed25519Key.from_private_key_file,
            paramiko.ECDSAKey.from_private_key_file,
            paramiko.RSAKey.from_private_key_file,
        ]
        # Optional legacy key types
        if hasattr(paramiko, "DSSKey"):
            loaders.append(paramiko.DSSKey.from_private_key_file)  # type: ignore[attr-defined]

        errors: list[str] = []
        for loader in loaders:
            try:
                return loader(str(key_path))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{loader.__qualname__}: {exc}")
        raise SSHError(
            f"Unable to load private key {key_path}: {'; '.join(errors)}"
        )

    def _connect_once(self) -> None:
        pkey = self._load_pkey()
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        connect_kwargs: dict = {
            "hostname": self.host,
            "port": self.port,
            "username": self.username,
            "pkey": pkey,
            "timeout": self.connect_timeout,
            "banner_timeout": self.banner_timeout,
            "auth_timeout": self.auth_timeout,
            "look_for_keys": self.look_for_keys,
            "allow_agent": self.allow_agent,
        }
        # Older network OS (e.g. Huawei S5720) often need:
        #   - KEX: diffie-hellman-group14-sha1 / group-exchange-sha1
        #   - pubkey auth with classic ssh-rsa (not rsa-sha2-*)
        # Preferred lists must include legacy KEX (see helper); empty "kex"
        # disabled list clears Paramiko filters that drop SHA-1 KEX.
        # Disabling rsa-sha2-* forces ssh-rsa signatures that old VRP accepts.
        if self.allow_legacy_algorithms:
            _ensure_legacy_ssh_preferences()
            connect_kwargs["disabled_algorithms"] = {
                "pubkeys": ["rsa-sha2-512", "rsa-sha2-256"],
                "kex": [],
                "ciphers": [],
                "macs": [],
            }

        client.connect(**connect_kwargs)
        transport = client.get_transport()
        if transport is None:
            client.close()
            raise SSHError("SSH transport is None after connect")
        transport.set_keepalive(30)

        channel = transport.open_session()
        channel.get_pty(term="vt100", width=200, height=50)
        channel.invoke_shell()
        channel.settimeout(1.0)

        self._client = client
        self._channel = channel
        self._recv_buffer = ""

        # Drain banner / initial prompt
        self._read_until_prompt(timeout=self.command_timeout)

        # Session-local: disable paging if permitted (does not change saved config).
        # Try Huawei then H3C variants; unrecognized CLI text still returns without
        # raising — inspect output and fall through. On total failure rely on More.
        for paging_cmd in _DISABLE_PAGING_COMMANDS:
            try:
                out = self.run(paging_cmd, timeout=15)
            except SSHError:
                continue
            lower = (out or "").lower()
            if any(
                token in lower
                for token in (
                    "unrecognized",
                    "unknown command",
                    "incomplete",
                    "invalid",
                    "wrong parameter",
                    "ambiguous",
                    "% error",
                    "未知命令",
                    "不完整",
                    "错误",
                )
            ):
                continue
            break

    def close(self) -> None:
        if self._channel is not None:
            try:
                self._channel.close()
            except Exception:  # noqa: BLE001
                pass
            self._channel = None
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
            self._client = None
        self._recv_buffer = ""

    def run(self, command: str, *, timeout: float | None = None) -> str:
        """
        Execute a command on the interactive shell and return cleaned output.

        Strips the echoed command line, More prompts, and trailing device prompt.
        """
        if self._channel is None or self._channel.closed:
            raise SSHError("SSH session is not connected")

        cmd_timeout = self.command_timeout if timeout is None else timeout

        # Clear any residual data
        self._drain_channel(quiet_ms=50)

        payload = command if command.endswith("\n") else command + "\n"
        self._send_bytes(payload.encode("utf-8"))

        raw = self._read_until_prompt(timeout=cmd_timeout)
        return self._clean_output(raw, command)

    def _send_bytes(self, data: bytes) -> None:
        """Send all bytes on the interactive channel (paramiko send may be partial)."""
        if self._channel is None or self._channel.closed:
            raise SSHError("SSH session is not connected")
        channel = self._channel
        offset = 0
        # Bound wait so a stuck channel cannot hang forever
        deadline = time.time() + 10.0
        while offset < len(data):
            if time.time() > deadline:
                raise SSHError(
                    f"Timed out sending {len(data)} bytes to {self.host} "
                    f"(sent {offset})"
                )
            try:
                sent = channel.send(data[offset:])
            except Exception as exc:  # noqa: BLE001
                raise SSHError(f"Channel send failed on {self.host}: {exc}") from exc
            if sent == 0:
                time.sleep(0.01)
                continue
            offset += sent

    def _drain_channel(self, quiet_ms: int = 50) -> None:
        if self._channel is None:
            return
        deadline = time.time() + quiet_ms / 1000.0
        while time.time() < deadline:
            if self._channel.recv_ready():
                try:
                    chunk = self._channel.recv(65535)
                except socket.timeout:
                    break
                if not chunk:
                    break
                self._recv_buffer += (
                    chunk.decode("utf-8", errors="replace")
                    .replace("\r\n", "\n")
                    .replace("\r", "\n")
                    .replace("\x00", "")
                )
                deadline = time.time() + quiet_ms / 1000.0
            else:
                time.sleep(0.01)

    def _read_until_prompt(self, *, timeout: float) -> str:
        if self._channel is None:
            raise SSHError("SSH session is not connected")

        channel = self._channel
        deadline = time.time() + timeout
        more_count = 0
        collected = self._recv_buffer
        self._recv_buffer = ""
        last_data_at = time.time()
        last_more_at = 0.0
        last_page_nudge_at = 0.0

        while True:
            now = time.time()
            if now > deadline:
                raise SSHError(
                    f"Command timed out after {timeout}s "
                    f"(host={self.host}, buffered={len(collected)} bytes)"
                )

            # Handle paging (Huawei/H3C "---- More ----", DPtech "--More(...)--")
            if _MORE_RE.search(collected):
                more_count += 1
                if more_count > self.max_more_pages:
                    raise SSHError(
                        f"Exceeded max More pages ({self.max_more_pages}) on {self.host}"
                    )
                # Remove the More marker and request next page
                collected = _MORE_RE.sub("", collected)
                # Also strip common terminal control around More
                collected = collected.replace("\x1b[42D", "").replace("\x1b[16D", "")
                # Drop trailing pure-whitespace left after More removal
                collected = re.sub(r"[ \t]+\Z", "", collected)
                try:
                    self._send_bytes(b" ")
                except SSHError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    raise SSHError(f"Failed to send page-continue space: {exc}") from exc
                last_data_at = time.time()
                last_more_at = last_data_at
                last_page_nudge_at = last_data_at
                # continue reading

            # Prompt detection: only when no More is pending and channel quiet
            if (
                not _MORE_RE.search(collected)
                and _looks_like_prompt(collected)
                and not channel.recv_ready()
            ):
                # brief quiet window to avoid cutting multi-line prompts mid-stream
                if time.time() - last_data_at >= 0.15:
                    return collected

            if channel.recv_ready():
                try:
                    chunk = channel.recv(65535)
                except socket.timeout:
                    chunk = b""
                if not chunk:
                    if channel.exit_status_ready() and not channel.recv_ready():
                        raise SSHError(f"SSH channel closed unexpectedly on {self.host}")
                    time.sleep(0.02)
                    continue
                text = chunk.decode("utf-8", errors="replace")
                # Normalize CR; strip NULs (seen in H3C login banners / DPtech More)
                text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
                collected += text
                last_data_at = time.time()
            else:
                # DPtech: after a More page-continue, the device may clear the
                # prompt with backspaces and then stall until another space.
                # If we recently handled More and stay quiet without a prompt,
                # nudge with an extra space (bounded).
                idle = time.time() - last_data_at
                if (
                    more_count > 0
                    and last_more_at > 0
                    and idle >= 0.6
                    and (time.time() - last_page_nudge_at) >= 0.6
                    and not _looks_like_prompt(collected)
                    and more_count < self.max_more_pages
                ):
                    try:
                        self._send_bytes(b" ")
                    except SSHError:
                        raise
                    except Exception as exc:  # noqa: BLE001
                        raise SSHError(
                            f"Failed to send page-nudge space: {exc}"
                        ) from exc
                    more_count += 1
                    last_page_nudge_at = time.time()
                time.sleep(0.02)

    def _clean_output(self, raw: str, command: str) -> str:
        text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
        # Strip any residual More markers
        text = _MORE_RE.sub("", text)
        # Strip ANSI escape sequences (basic)
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
        text = text.replace("\x08", "")  # backspace
        # Collapse runs of spaces left by terminal clear-of-More sequences
        text = re.sub(r"[ \t]{8,}", " ", text)

        lines = text.split("\n")
        # Drop first line if it echoes the command
        if lines:
            first = lines[0].strip()
            cmd = command.strip()
            if first == cmd or first.endswith(cmd) or cmd in first:
                lines = lines[1:]

        # Drop trailing prompt line(s)
        while lines and _is_prompt_line(lines[-1]):
            lines.pop()

        # Trim leading/trailing empty lines
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()

        return "\n".join(lines) + ("\n" if lines else "")

def _is_prompt_line(line: str) -> bool:
    # Drop NULs / other C0 controls that some vendors inject into banners
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", line).strip()
    if not s:
        return False
    if re.fullmatch(r"<[^>]+>", s):
        return True
    if re.fullmatch(r"\[[^\]]+\]", s):
        return True
    if re.fullmatch(r"[\w\-./]+[>#]\s*", s):
        return True
    return False


def _looks_like_prompt(buffer: str) -> bool:
    if not buffer:
        return False
    # Examine the last non-empty line
    cleaned = buffer.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = cleaned.split("\n")
    last = ""
    for line in reversed(lines):
        if line.strip():
            last = line
            break
    if not last:
        return False
    if _MORE_RE.search(last):
        return False
    return _is_prompt_line(last) or bool(_PROMPT_RE.search(cleaned[-200:]))
