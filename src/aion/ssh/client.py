"""Reusable SSH client with timeout, retry, and Huawei/H3C/DPtech paging support."""

from __future__ import annotations

import codecs
import logging
import re
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable, cast

import paramiko
from paramiko.auth_handler import AuthHandler
from paramiko.common import (
    MSG_USERAUTH_INFO_REQUEST,
    MSG_USERAUTH_PK_OK,
    cMSG_USERAUTH_REQUEST,
)
from paramiko.hostkeys import HostKeyEntry, HostKeys
from paramiko.message import Message

from aion.cli_reject import paging_disable_rejected

_LOG = logging.getLogger(__name__)


class SSHError(Exception):
    """SSH connection or command execution failure.

    ``partial`` is the text already read when an idle timeout fires.
    Other failures leave it unset. Collect writes a capped copy into the
    command raw file; this attribute is not a second timer.
    """

    partial: str | None

    def __init__(self, message: str, *, partial: str | None = None) -> None:
        super().__init__(message)
        self.partial = partial


class HostKeyMismatchError(SSHError):
    """Peer host key does not match known_hosts. Do not retry."""


def _is_key_or_auth_ssh_error(exc: SSHError) -> bool:
    """True when SSHError is a missing/unloadable key, auth, or host-key failure."""
    if isinstance(exc, HostKeyMismatchError):
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "no ssh private key configured",
            "private key not found",
            "unable to load private key",
            "publickey authentication failed",
            "authentication failed",
            "authentication exception",
            "host key verification failed",
            "does not match known_hosts",
            "failed to persist known_hosts",
            "unable to read known_hosts",
        )
    )


def _is_retryable_connect_error(exc: BaseException) -> bool:
    """Network-class connect failures may retry; auth/key failures must not.

    Retry: connect timeout, banner/EOF, transient OSError, handshake SSHException.
    Never retry: AuthenticationException, missing/unloadable private key,
    host-key mismatch, or known_hosts I/O after a completed handshake.
    """
    if isinstance(exc, HostKeyMismatchError):
        return False
    if isinstance(exc, paramiko.AuthenticationException):
        return False
    if isinstance(exc, (TimeoutError, socket.timeout, EOFError)):
        return True
    if isinstance(exc, OSError):
        return True
    if isinstance(exc, paramiko.SSHException):
        # AuthenticationException already returned False above (it subclasses this).
        return True
    if isinstance(exc, SSHError):
        if _is_key_or_auth_ssh_error(exc):
            return False
        cause = exc.__cause__
        if cause is not None and cause is not exc:
            if isinstance(cause, (paramiko.AuthenticationException, HostKeyMismatchError)):
                return False
            if _is_retryable_connect_error(cause):
                return True
        msg = str(exc).lower()
        if any(
            token in msg
            for token in ("tcp connect", "timed out", "timeout", "banner", "eof")
        ):
            return True
        return False
    return False


# Paging prompts across vendors (optional ANSI / trailing spaces / NUL already stripped):
#   Huawei/H3C: "---- More ----"
#   DPtech Conplat: "--More(CTRL+C break)--"
_MORE_RE = re.compile(
    r"-{2,}\s*More(?:\s*-{2,}|\s*\([^)]*\)\s*-{0,2})",
    re.IGNORECASE,
)
# Typical VRP/Comware prompts: <hostname>  [hostname]  hostname#  hostname>
# LAN-172: no re.MULTILINE. "$" must anchor to the end of the tail; with MULTILINE a
# "[...]" or "<...>" line in the middle of the output counted as the prompt, and run()
# returned early with truncated output recorded as success.
_PROMPT_RE = re.compile(
    r"(?:^|\n)\s*(?:<[^>\r\n]+>|\[[^\]\r\n]+\])\s*$",
)
# Tail window for an active paging marker after the screen is rendered.
# Full-buffer regex on large configs is O(n²) per recv loop. Prompt detection
# uses the last non-empty visible line, not this window: a marker can sit
# outside the window after the device has already erased it.
_SCAN_WINDOW = 512
_SEND_DEADLINE_S = 10.0
# Interactive PTY width in get_pty; used to recognize wrapped command echo.
_PTY_WIDTH = 200

# Session-local paging disable (read-only; does not save config).
# Huawei: screen-length 0 temporary
# H3C Comware: screen-length disable
_DISABLE_PAGING_COMMANDS = (
    "screen-length 0 temporary",
    "screen-length disable",
)

# Older Huawei switches (e.g. S5720) only offer these KEX algorithms.
# When enabled they are *appended* (modern-first). Never prepend onto the
# Transport class. Paramiko 4+ removed SHA-1 KEX — project pins >=3.5,<4.
_LEGACY_KEX = (
    "diffie-hellman-group14-sha1",
    "diffie-hellman-group-exchange-sha1",
    "diffie-hellman-group1-sha1",
)
_LEGACY_KEY_TYPES = ("ssh-rsa",)

DEFAULT_KNOWN_HOSTS = Path.home() / ".ssh" / "known_hosts"


def resolve_known_hosts_path(path: Path | str | None) -> Path:
    """Expand settings/CLI path; empty or None → ~/.ssh/known_hosts."""
    if path is None:
        return DEFAULT_KNOWN_HOSTS
    text = str(path).strip()
    if not text:
        return DEFAULT_KNOWN_HOSTS
    return Path(text).expanduser()


def host_key_fingerprint(key: paramiko.PKey) -> str:
    """OpenSSH-style SHA256 fingerprint (paramiko 3.2+ ``PKey.fingerprint``)."""
    return key.fingerprint


def known_hosts_lookup_names(host: str, port: int) -> list[str]:
    """OpenSSH host tokens: ``[host]:port`` first when port is not 22."""
    if int(port) != 22:
        return [f"[{host}]:{port}", host]
    return [host]


def _legacy_disabled_algorithms() -> dict[str, list[str]]:
    """Per-connection only: force classic ssh-rsa for old RSA peers (S5720)."""
    return {
        "pubkeys": ["rsa-sha2-512", "rsa-sha2-256"],
        "kex": [],
        "ciphers": [],
        "macs": [],
    }


def apply_ssh_algorithm_policy(
    transport: paramiko.Transport,
    *,
    allow_legacy: bool,
) -> None:
    """Set KEX / host-key / pubkey policy on this Transport instance only.

    ``allow_legacy=True``: modern KEX first, then SHA-1 KEX; disable rsa-sha2
    so old RSA devices can auth with ssh-rsa.
    ``allow_legacy=False``: do not offer SHA-1 KEX; do not disable rsa-sha2.

    Never assigns ``paramiko.Transport`` class ``_preferred_*`` attributes.
    """
    sec = transport.get_security_options()
    available_kex = set(getattr(type(transport), "_kex_info", {}) or {})
    current_kex = list(sec.kex)
    modern = [name for name in current_kex if name not in _LEGACY_KEX]
    if allow_legacy:
        extra = [
            name
            for name in _LEGACY_KEX
            if name in available_kex and name not in modern
        ]
        sec.kex = modern + extra
        key_types = list(sec.key_types)
        available_keys = set(getattr(type(transport), "_key_info", {}) or {})
        extra_keys = [
            name
            for name in _LEGACY_KEY_TYPES
            if name not in key_types and name in available_keys
        ]
        if extra_keys:
            sec.key_types = key_types + extra_keys
        transport.disabled_algorithms = _legacy_disabled_algorithms()
        return
    sec.kex = modern


def verify_host_key(
    *,
    host: str,
    port: int,
    remote_key: paramiko.PKey,
    known_hosts_path: Path | str,
) -> str:
    """Check the peer host key against an OpenSSH known_hosts file.

    Returns ``\"match\"`` or ``\"tofu\"``. Raises ``HostKeyMismatchError``
    when the host is already listed but the presented key does not match.
    Unknown hosts are accepted and **appended** (not a full-file rewrite).
    """
    path = resolve_known_hosts_path(known_hosts_path)
    hosts = HostKeys()
    if path.is_file():
        try:
            hosts.load(str(path))
        except OSError as exc:
            raise SSHError(f"Unable to read known_hosts {path}: {exc}") from exc
        except Exception as exc:
            # LAN-172: paramiko's InvalidHostKey (a bad line, a @marker line, two keys
            # joined on one line) is not an OSError and escaped as a raw traceback.
            # Name the line so the operator can fix the file; never retried.
            raise SSHError(
                f"Unable to read known_hosts {path}: line {_bad_known_hosts_line(path)} "
                f"cannot be parsed ({type(exc).__name__}). Fix or delete that line."
            ) from exc

    found = None
    for name in known_hosts_lookup_names(host, port):
        found = hosts.lookup(name)
        if found:
            break

    key_type = remote_key.get_name()
    fingerprint = host_key_fingerprint(remote_key)

    if found:
        for stored in found.values():
            if stored == remote_key:
                return "match"
        stored_desc = "; ".join(
            f"{stored.get_name()} {host_key_fingerprint(stored)}"
            for stored in found.values()
        )
        raise HostKeyMismatchError(
            f"SSH host key verification failed for {host}:{port}: "
            f"remote key type={key_type} fingerprint={fingerprint} "
            f"does not match known_hosts ({path}) entries [{stored_desc}]. "
            f"If the device was legitimately re-keyed, delete the old line "
            f"for this host in known_hosts and reconnect (TOFU will rewrite). "
            f"Refusing to continue (possible MITM)."
        )

    add_name = known_hosts_lookup_names(host, port)[0]
    _tofu_append_known_hosts(path, add_name, remote_key)
    _LOG.warning(
        "TOFU: accepted new SSH host key for %s:%s type=%s fingerprint=%s; "
        "appended to %s",
        host,
        port,
        key_type,
        fingerprint,
        path,
    )
    return "tofu"


def _bad_known_hosts_line(path: Path) -> str:
    """Return the 1-based number of the first line paramiko cannot parse, or ``?``."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "?"
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            HostKeyEntry.from_line(line, lineno)
        except Exception:
            return str(lineno)
    return "?"


def _ends_without_newline(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            fh.seek(0, 2)
            if fh.tell() == 0:
                return False
            fh.seek(-1, 2)
            return fh.read(1) != b"\n"
    except FileNotFoundError:
        return False


def _tofu_append_known_hosts(path: Path, hostname: str, key: paramiko.PKey) -> None:
    """Append one OpenSSH known_hosts line. Does not rewrite the rest of the file.

    LAN-172: a hand-edited file may end without a newline; start the new entry on a
    fresh line, or it is glued to the last key and the file no longer loads.
    """
    entry = HostKeyEntry([hostname], key)
    line = entry.to_line()
    if not line:
        raise SSHError(f"Unable to format known_hosts line for {hostname}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        prefix = "\n" if _ends_without_newline(path) else ""
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(prefix + line)
    except OSError as exc:
        raise SSHError(
            f"TOFU accepted key for {hostname} but failed to persist "
            f"known_hosts {path}: {exc}"
        ) from exc


def _remote_needs_twostep_pubkey(remote_version: str) -> bool:
    """Old Huawei SSH (AC6005 / HUAWEI-1.5) ignores signed-only publickey."""
    return "HUAWEI-1.5" in (remote_version or "").upper()


class _TwoStepPublicKeyAuth(AuthHandler):
    """RFC 4252 publickey: unsigned probe, then signed request.

    Paramiko's default handler sends the signed request immediately after
    SERVICE_ACCEPT. Huawei HUAWEI-1.5 accepts that packet but never replies;
    OpenSSH's probe-then-sign sequence works. Packet type 60 is PK_OK here
    (same number as keyboard-interactive INFO_REQUEST).
    """

    def __init__(self, transport: paramiko.Transport) -> None:
        super().__init__(transport)
        self._probe_algorithm: str | None = None
        self._probe_bits: Any = None

    @property
    def _client_handler_table(self) -> dict[int, Callable[..., Any]]:
        # AuthHandler stubs omit this property; super() is inferred as object.
        table = cast(Any, super())._client_handler_table.copy()
        table[MSG_USERAUTH_PK_OK] = self._parse_userauth_pk_ok
        table[MSG_USERAUTH_INFO_REQUEST] = self._parse_userauth_pk_ok
        return table

    def _parse_service_accept(self, m: Message) -> None:
        service = m.get_text()
        if service != "ssh-userauth" or self.auth_method != "publickey":
            return
        if self.private_key is None:
            return
        username = self.username or ""
        # AuthHandler / Transport internals are untyped in paramiko stubs.
        parent = cast(Any, self)
        transport = cast(Any, self.transport)
        key_type, bits = parent._get_key_type_and_bits(self.private_key)
        algorithm = parent._finalize_pubkey_algorithm(key_type)
        self._probe_algorithm = algorithm
        self._probe_bits = bits
        msg = Message()
        msg.add_byte(cMSG_USERAUTH_REQUEST)
        msg.add_string(username)
        msg.add_string("ssh-connection")
        msg.add_string("publickey")
        msg.add_boolean(False)
        msg.add_string(algorithm)
        msg.add_string(bits)
        transport._send_message(msg)

    def _parse_userauth_pk_ok(self, m: Message) -> None:
        if self.private_key is None or not self._probe_algorithm:
            return
        username = self.username or ""
        algorithm = self._probe_algorithm
        bits = self._probe_bits
        parent = cast(Any, self)
        transport = cast(Any, self.transport)
        blob = parent._get_session_blob(
            self.private_key,
            "ssh-connection",
            username,
            algorithm,
        )
        sig = self.private_key.sign_ssh_data(blob, algorithm)
        msg = Message()
        msg.add_byte(cMSG_USERAUTH_REQUEST)
        msg.add_string(username)
        msg.add_string("ssh-connection")
        msg.add_string("publickey")
        msg.add_boolean(True)
        msg.add_string(algorithm)
        msg.add_string(bits)
        msg.add_string(sig)
        transport._send_message(msg)


class SSHClient:
    """
    Paramiko-based interactive SSH session for network devices.

    - Public key authentication (RFC 4252 two-step for HUAWEI-1.5)
    - Host-key check after handshake (known_hosts match / mismatch / TOFU)
    - Per-connection legacy KEX (modern-first; no Transport class mutation)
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
        known_hosts_path: Path | str | None = None,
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
        self.known_hosts_path = resolve_known_hosts_path(known_hosts_path)

        self._client: paramiko.SSHClient | None = None
        self._channel: paramiko.Channel | None = None
        self._recv_buffer = ""
        # LAN-172: set when a command idle-times out. The device may still finish
        # that command later; the next run() first waits for its prompt so the late
        # output is not written into the next command's raw file.
        self._resync_needed = False
        # Incremental UTF-8 so a multi-byte glyph split across TCP recvs is not
        # independently decoded (errors=replace would permanently insert U+FFFD).
        self._decoder: codecs.IncrementalDecoder | None = None

    def __enter__(self) -> "SSHClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def connect(self) -> None:
        """Connect with retries for network errors only. Raises SSHError on failure.

        AuthenticationException and missing/unloadable-key errors are not retried
        (one attempt then raise) to avoid AAA lockout. Only network-class errors
        (connect timeout, banner/EOF, transient OSError) retry up to max_retries.
        """
        last_error: Exception | None = None
        attempts = 0
        for attempt in range(1, self.max_retries + 1):
            attempts = attempt
            try:
                self._connect_once()
                return
            except Exception as exc:  # noqa: BLE001 — normalize to SSHError
                last_error = exc
                self.close()
                if not _is_retryable_connect_error(exc) or attempt >= self.max_retries:
                    break
                time.sleep(self.retry_interval)
        raise SSHError(
            f"SSH connect failed after {attempts} attempt(s) "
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

    def _open_transport(self) -> paramiko.Transport:
        """TCP + SSH handshake + host-key check (no userauth)."""
        try:
            sock = socket.create_connection(
                (self.host, self.port),
                timeout=self.connect_timeout,
            )
        except OSError as exc:
            raise SSHError(
                f"TCP connect failed to {self.host}:{self.port}: {exc}"
            ) from exc
        transport: paramiko.Transport | None = None
        try:
            transport = paramiko.Transport(sock)
            transport.banner_timeout = self.banner_timeout
            transport.auth_timeout = self.auth_timeout
            apply_ssh_algorithm_policy(
                transport, allow_legacy=self.allow_legacy_algorithms
            )
            transport.start_client(timeout=self.connect_timeout)
            remote_key = transport.get_remote_server_key()
            verify_host_key(
                host=self.host,
                port=self.port,
                remote_key=remote_key,
                known_hosts_path=self.known_hosts_path,
            )
        except Exception:
            if transport is not None:
                try:
                    transport.close()
                except Exception:  # noqa: BLE001 — best-effort teardown
                    pass
            else:
                try:
                    sock.close()
                except Exception:  # noqa: BLE001
                    pass
            raise
        return transport

    def _auth_publickey_twostep(
        self,
        transport: paramiko.Transport,
        pkey: paramiko.PKey,
    ) -> None:
        handler = _TwoStepPublicKeyAuth(transport)
        transport.auth_handler = handler
        event = threading.Event()
        handler.auth_publickey(self.username, pkey, event)
        handler.wait_for_response(event)
        if not transport.is_authenticated():
            raise paramiko.AuthenticationException(
                "Two-step publickey authentication failed"
            )

    def _connect_once(self) -> None:
        pkey = self._load_pkey()
        transport = self._open_transport()
        try:
            remote = transport.remote_version or ""
            if _remote_needs_twostep_pubkey(remote):
                self._auth_publickey_twostep(transport, pkey)
            else:
                try:
                    transport.auth_publickey(self.username, pkey)
                except paramiko.AuthenticationException:
                    # Signed-only publickey timed out or was rejected.
                    # Retry RFC 4252 probe-then-sign on a fresh connection.
                    transport.close()
                    transport = self._open_transport()
                    self._auth_publickey_twostep(transport, pkey)
            if not transport.is_authenticated():
                raise SSHError(
                    f"SSH publickey authentication failed for "
                    f"{self.username}@{self.host}:{self.port}"
                )
            transport.set_keepalive(30)
            channel = transport.open_session()
            channel.get_pty(term="vt100", width=200, height=50)
            channel.invoke_shell()
            channel.settimeout(1.0)
        except Exception:
            transport.close()
            raise

        client = paramiko.SSHClient()
        # Host-key check already ran on this Transport after start_client.
        # Attach so close() still tears down the session (no SSHClient.connect).
        cast(Any, client)._transport = transport

        self._client = client
        self._channel = channel
        self._recv_buffer = ""
        self._reset_decoder()

        # Drain banner / initial prompt
        self._read_until_prompt(timeout=self.command_timeout)

        # Session-local: disable paging if permitted (does not change saved config).
        # Try Huawei then H3C variants; unrecognized / invalid CLI text still
        # returns without raising — try the next command. On total failure rely
        # on More. Shared tokens: aion.cli_reject (collect uses a narrower set).
        for paging_cmd in _DISABLE_PAGING_COMMANDS:
            try:
                out = self.run(paging_cmd, timeout=15)
            except SSHError:
                continue
            if paging_disable_rejected(out):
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
        self._flush_decoder()
        self._recv_buffer = ""

    def _reset_decoder(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def _flush_decoder(self) -> None:
        """Finish incremental decode at session end (incomplete tail → U+FFFD)."""
        if self._decoder is None:
            return
        try:
            self._decoder.decode(b"", final=True)
        except Exception:  # noqa: BLE001 — session is ending; drop leftover state
            pass
        self._decoder = None

    def _decode_incoming(self, chunk: bytes, *, final: bool = False) -> str:
        """Decode one recv chunk with session-lifetime UTF-8 state. Never per-chunk decode."""
        if self._decoder is None:
            self._reset_decoder()
        assert self._decoder is not None
        text = self._decoder.decode(chunk, final)
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")

    def run(self, command: str, *, timeout: float | None = None) -> str:
        """
        Execute a command on the interactive shell and return cleaned output.

        Strips the echoed command line, More prompts, and trailing device prompt.
        """
        if self._channel is None or self._channel.closed:
            raise SSHError("SSH session is not connected")

        cmd_timeout = self.command_timeout if timeout is None else timeout

        if self._resync_needed:
            self._resync_needed = False
            try:
                self._read_until_prompt(timeout=cmd_timeout)
            except SSHError as exc:
                raise SSHError(
                    f"Session on {self.host} is still busy with the previous timed-out "
                    f"command; not sending {command.strip()!r} so its output is not "
                    f"misattributed ({exc})"
                ) from exc

        # Discard residual bytes so they are not prepended to this command.
        self._drain_channel(quiet_ms=50)

        payload = command if command.endswith("\n") else command + "\n"
        self._send_bytes(payload.encode("utf-8"))

        raw = self._read_until_prompt(timeout=cmd_timeout)
        return self._clean_output(raw, command)

    def _send_bytes(self, data: bytes) -> None:
        """Send all bytes on the interactive channel (paramiko send may be partial).

        ``channel.settimeout(1.0)`` makes a single ``send`` raise ``socket.timeout``
        long before the 10s bound; retry until the send deadline.
        """
        if self._channel is None or self._channel.closed:
            raise SSHError("SSH session is not connected")
        channel = self._channel
        offset = 0
        deadline = time.time() + _SEND_DEADLINE_S
        while offset < len(data):
            if time.time() > deadline:
                raise SSHError(
                    f"Timed out sending {len(data)} bytes to {self.host} "
                    f"(sent {offset})"
                )
            try:
                sent = channel.send(data[offset:])
            except (TimeoutError, socket.timeout):
                time.sleep(0.01)
                continue
            except Exception as exc:  # noqa: BLE001
                raise SSHError(f"Channel send failed on {self.host}: {exc}") from exc
            if not sent:
                time.sleep(0.01)
                continue
            offset += sent

    def _drain_channel(self, quiet_ms: int = 50) -> None:
        """Drop leftover channel data. Do not keep it for the next command.

        Bytes are still decoded so the incremental UTF-8 decoder stays consistent
        while draining; decoded text is discarded. After a quiet period the
        decoder is reset so an incomplete leftover glyph cannot complete into
        the next command.
        """
        self._recv_buffer = ""
        if self._channel is None:
            return
        deadline = time.time() + quiet_ms / 1000.0
        discarded = False
        while time.time() < deadline:
            if self._channel.recv_ready():
                try:
                    chunk = self._channel.recv(65535)
                except socket.timeout:
                    break
                if not chunk:
                    break
                discarded = True
                self._decode_incoming(chunk)
                deadline = time.time() + quiet_ms / 1000.0
            else:
                time.sleep(0.01)
        if discarded:
            self._reset_decoder()

    def _read_until_prompt(self, *, timeout: float) -> str:
        if self._channel is None:
            raise SSHError("SSH session is not connected")

        channel = self._channel
        more_count = 0
        collected = self._recv_buffer
        self._recv_buffer = ""
        last_data_at = time.time()
        last_more_at = 0.0
        last_page_nudge_at = 0.0
        # Cells update only with new text. A quiet poll reuses the tail.
        screen = _Screen()
        if collected:
            screen.feed(collected)

        def _check_idle() -> None:
            if time.time() - last_data_at > timeout:
                self._resync_needed = True
                raise SSHError(
                    f"Command idle-timed out after {timeout}s without data "
                    f"(host={self.host}, buffered={len(collected)} bytes)",
                    partial=collected,
                )

        while True:
            # Idle timeout, not a wall clock. Command body refreshes the wait so
            # a slow but still-growing config can finish. Paging echo does not:
            # CSI/C0 controls and the page-continue space must not reset
            # config_command_timeout, or each nudge echo runs the read out to
            # max_more_pages. No minimum byte count — one surviving body byte
            # is enough. The same deadline is checked while draining, so a
            # channel that stays ready with control-only echoes cannot run past it.
            _check_idle()

            # Read every chunk the channel already has before deciding. A pager
            # erase split after the More token must not send a space when the
            # redrawn prompt is already buffered in the next chunk.
            while channel.recv_ready():
                _check_idle()
                try:
                    chunk = channel.recv(65535)
                except socket.timeout:
                    chunk = b""
                if not chunk:
                    if channel.exit_status_ready() and not channel.recv_ready():
                        raise SSHError(
                            f"SSH channel closed unexpectedly on {self.host}"
                        )
                    break
                # Body growth refreshes the idle timer. Paging echo (controls,
                # the echoed page-continue space, bytes erased by backspace in
                # this same chunk) does not.
                decoded = self._decode_incoming(chunk)
                if _recv_advances_body(chunk):
                    last_data_at = time.time()
                collected += decoded
                if decoded:
                    screen.feed(decoded)
            _check_idle()

            tail = screen.tail(_SCAN_WINDOW)
            consumed = (
                _drop_active_pager(screen.render())
                if _paging_more_span(tail) is not None
                else None
            )
            if consumed is not None:
                more_count += 1
                if more_count > self.max_more_pages:
                    raise SSHError(
                        f"Exceeded max More pages ({self.max_more_pages}) on {self.host}"
                    )
                collected = consumed
                screen.reset_from_visible(collected)
                try:
                    self._send_bytes(b" ")
                except SSHError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    raise SSHError(f"Failed to send page-continue space: {exc}") from exc
                last_data_at = time.time()
                last_more_at = last_data_at
                last_page_nudge_at = last_data_at
                continue

            at_prompt = _prompt_from_parts(screen.last_nonempty_line(), tail)
            # LAN-172: after the peer closes, recv_ready() stays False, so the
            # drain loop above never saw the empty recv and the read waited out
            # the full idle timeout. Report the close at once.
            if not channel.recv_ready() and (channel.closed or getattr(channel, "eof_received", False)):
                if at_prompt:
                    return collected
                raise SSHError(
                    f"SSH channel closed unexpectedly on {self.host}", partial=collected
                )
            if at_prompt and not channel.recv_ready():
                if time.time() - last_data_at >= 0.15:
                    return collected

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
                and not at_prompt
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
        # Render first so an erased pager and its backspaces cannot survive as
        # configuration text, and so the redrawn prompt is one trailing line.
        text = _terminal_visible(raw)
        text = _strip_tail_paging_more(text)
        # Strip ANSI escape sequences (basic)
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
        text = text.replace("\x08", "")  # backspace
        # Keep column alignment. Pager erase is already applied by the screen
        # render above; a leftover pad is trailing whitespace, not a gap in
        # the line. Do not collapse runs of spaces or tabs.
        lines = [line.rstrip() for line in text.split("\n")]
        lines = _strip_echoed_command(lines, command)

        # Padding after a redrawn prompt is whitespace-only lines. Drop those
        # before the prompt, or the prompt stays in the command text.
        while lines and not lines[-1].strip():
            lines.pop()
        while lines and _is_prompt_line(lines[-1]):
            lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()

        while lines and not lines[0].strip():
            lines.pop(0)

        return "\n".join(lines) + ("\n" if lines else "")


def _recv_advances_body(chunk: bytes) -> bool:
    """True when this recv leaves command body, not only paging echo.

    Echo is CSI and other ESC sequences, C0 controls (CR, LF, backspace), DEL,
    and the space sent to continue a page. A backspace or DEL in the same chunk
    erases a body byte that arrived earlier in that chunk. Net surviving body
    refreshes the idle timer. There is no size threshold and no wall-clock cap.
    """
    pending = 0
    i = 0
    n = len(chunk)
    while i < n:
        b = chunk[i]
        if b == 0x1B:
            if i + 1 < n and chunk[i + 1] == 0x5B:  # ESC [
                i += 2
                while i < n and 0x20 <= chunk[i] <= 0x3F:
                    i += 1
                if i < n and 0x40 <= chunk[i] <= 0x7E:
                    i += 1
                continue
            i += 2 if i + 1 < n else 1
            continue
        if b in (0x08, 0x7F):
            if pending:
                pending -= 1
            i += 1
            continue
        if b <= 0x20:
            i += 1
            continue
        pending += 1
        i += 1
    return pending > 0


def _csi_count(params: str) -> int:
    """VT100 count for CSI cursor motion. Zero and empty mean one step."""
    part = params.split(";", 1)[0]
    digits = "".join(ch for ch in part if ch.isdigit())[:6]
    if not digits:
        return 1
    value = int(digits)
    if value <= 0:
        return 1
    return min(value, _PTY_WIDTH)


class _Screen:
    """Visible terminal cells. ``feed`` applies only the new text.

    The cursor and any unfinished ESC sequence survive across chunks. A quiet
    poll reuses the cached tail and the last line; it does not walk the buffer
    again. Rendering the whole screen is reserved for a one-shot call and for
    removing an active pager.
    """

    def __init__(self) -> None:
        self.rows: list[list[str]] = [[]]
        self.col = 0
        self._pending = ""
        self._tail: str | None = None
        self._tail_limit = -1
        self._last_line: str | None = None
        self._visible: str | None = None

    def feed(self, text: str) -> None:
        if not text and not self._pending:
            return
        data = self._pending + text
        self._pending = ""
        self._apply(data)
        self._invalidate()

    def reset_from_visible(self, text: str) -> None:
        """Replace cells with text that is already a rendered screen."""
        self.rows = [list(line) for line in text.split("\n")] or [[]]
        self.col = len(self.rows[-1])
        self._pending = ""
        self._invalidate()
        self._visible = text

    def render(self) -> str:
        if self._visible is None:
            self._visible = "\n".join("".join(row) for row in self.rows)
        return self._visible

    def tail(self, limit: int) -> str:
        if self._tail is not None and self._tail_limit == limit:
            return self._tail
        self._tail = self._build_tail(limit)
        self._tail_limit = limit
        return self._tail

    def last_nonempty_line(self) -> str:
        if self._last_line is not None:
            return self._last_line
        found = ""
        for row in reversed(self.rows):
            text = "".join(row)
            if text.strip():
                found = text
                break
        self._last_line = found
        return found

    def _invalidate(self) -> None:
        self._tail = None
        self._tail_limit = -1
        self._last_line = None
        self._visible = None

    def _build_tail(self, limit: int) -> str:
        if limit <= 0:
            return ""
        parts: list[str] = []
        need = limit
        for index in range(len(self.rows) - 1, -1, -1):
            row = self.rows[index]
            if len(row) >= need:
                parts.append("".join(row[-need:]))
                break
            parts.append("".join(row))
            need -= len(row)
            if need <= 0 or index == 0:
                break
            parts.append("\n")
            need -= 1
            if need <= 0:
                break
        parts.reverse()
        return "".join(parts)

    def _apply(self, text: str) -> None:
        rows = self.rows
        col = self.col
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch == "\x1b":
                if i + 1 >= n:
                    self._pending = text[i:]
                    self.col = col
                    return
                if text[i + 1] != "[":
                    i += 2
                    continue
                j = i + 2
                while j < n and "\x20" <= text[j] <= "\x3f":
                    j += 1
                if j >= n:
                    self._pending = text[i:]
                    self.col = col
                    return
                if not ("\x40" <= text[j] <= "\x7e"):
                    # Drop the ESC [ parameters and reprocess this character.
                    i = j
                    continue
                params = text[i + 2 : j]
                final = text[j]
                i = j + 1
                if final == "D":
                    col = max(0, col - _csi_count(params))
                elif final == "C":
                    col = min(_PTY_WIDTH * 4, col + _csi_count(params))
                elif final == "K" and col < len(rows[-1]):
                    del rows[-1][col:]
                continue
            if ch in ("\x08", "\x7f"):
                col = max(0, col - 1)
                i += 1
                continue
            if ch == "\r":
                col = 0
                i += 1
                continue
            if ch == "\n":
                rows.append([])
                col = 0
                i += 1
                continue
            if ch == "\x00":
                i += 1
                continue
            row = rows[-1]
            if col > len(row):
                row.extend(" " * (col - len(row)))
            if col == len(row):
                row.append(ch)
            else:
                row[col] = ch
            col += 1
            i += 1
        self.col = col


def _terminal_visible(text: str) -> str:
    """Reduce backspace, CR, DEL, and CSI cursor motion to the visible screen.

    A backspace only moves the cursor left. Later characters overwrite. That is
    how a pager line disappears: the ``--More--`` field, 24 backspaces, 24
    spaces, 24 backspaces, then the CLI prompt drawn on the same columns.
    Deleting the backspace characters without overwriting leaves the pager text
    in the line and the prompt check rejects it. ``_Screen.feed`` applies the
    same rules to one new chunk.
    """
    if not text:
        return ""
    screen = _Screen()
    screen.feed(text)
    return screen.render()


def _drop_active_pager(visible: str) -> str | None:
    """Return ``visible`` with an active tail pager removed.

    ``None`` means the visible tail is not a pager. The argument is already a
    screen from ``_terminal_visible``; this function does not render again.
    """
    span = _paging_more_span(visible)
    if span is None:
        return None
    start, end = span
    out = visible[:start] + visible[end:]
    # Historical pager-echo scrub. Visible text has already applied CSI.
    out = out.replace("\x1b[42D", "").replace("\x1b[16D", "")
    return re.sub(r"[ \t]+\Z", "", out)


def _consume_paging_more(buffer: str) -> str | None:
    """Render ``buffer`` once and drop an active tail pager.

    ``None`` means the visible tail is not a pager. A marker the device has
    already overwritten is not active, so the caller must not send a space.
    The read loop uses ``_drop_active_pager`` on a cached screen instead.
    """
    return _drop_active_pager(_terminal_visible(buffer))


def _paging_more_span(buffer: str) -> tuple[int, int] | None:
    """Return (start, end) of a paging More marker at the buffer tail.

    Body text that merely contains ``--More--`` is not paging: only a marker
    with nothing but whitespace after it (inside the tail window) qualifies.
    """
    if not buffer:
        return None
    window_start = max(0, len(buffer) - _SCAN_WINDOW)
    window = buffer[window_start:]
    last: re.Match[str] | None = None
    for match in _MORE_RE.finditer(window):
        last = match
    if last is None:
        return None
    if window[last.end() :].strip():
        return None
    return window_start + last.start(), window_start + last.end()


def _strip_tail_paging_more(text: str) -> str:
    """Remove leftover paging More at the tail only (never a global sub)."""
    out = text
    while True:
        span = _paging_more_span(out)
        if span is None:
            return out
        start, end = span
        out = out[:start] + out[end:]
        out = re.sub(r"[ \t]+\Z", "", out)


def _strip_echoed_command(lines: list[str], command: str) -> list[str]:
    """Drop echoed command line(s), including PTY wraps near width 200.

    Do not use ``cmd in first``: a line that merely contains the command
    substring would be deleted.
    """
    cmd = command.strip()
    if not lines or not cmd:
        return lines
    first = lines[0].strip()
    if first == cmd or first.endswith(cmd):
        return lines[1:]
    if not first or not cmd.startswith(first):
        return lines
    if len(first) < min(len(cmd), _PTY_WIDTH - 8):
        return lines
    acc = first
    used = 1
    while used < len(lines) and len(acc) < len(cmd):
        nxt = lines[used].strip()
        if not nxt or _is_prompt_line(lines[used]):
            break
        if not cmd.startswith(acc + nxt):
            break
        acc += nxt
        used += 1
        if acc == cmd:
            return lines[used:]
    return lines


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


def _prompt_from_parts(last_line: str, tail: str) -> bool:
    """True when the visible tail is a CLI prompt and not an active pager.

    ``last_line`` is the last non-empty visible line. ``tail`` is the last
    ``_SCAN_WINDOW`` visible characters. Neither argument is rendered here.
    """
    if not last_line and not tail:
        return False
    if last_line:
        if _MORE_RE.search(last_line):
            return False
        if _is_prompt_line(last_line):
            return True
    return bool(_PROMPT_RE.search(tail)) if tail else False


def _prompt_on_screen(visible: str) -> bool:
    """True when ``visible`` already shows a CLI prompt and no active pager.

    Does not render. The raw line still contains pager text after a pager erase;
    that check belongs to ``_terminal_visible``, before this function.
    """
    if not visible:
        return False
    lines = visible.split("\n")
    last = ""
    for line in reversed(lines):
        if line.strip():
            last = line
            break
    tail = visible[-_SCAN_WINDOW:] if len(visible) > _SCAN_WINDOW else visible
    return _prompt_from_parts(last, tail)


def _looks_like_prompt(buffer: str) -> bool:
    if not buffer:
        return False
    return _prompt_on_screen(_terminal_visible(buffer))
