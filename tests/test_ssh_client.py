"""SSH session receive decode and connect-retry classification (no live devices)."""

from __future__ import annotations

import socket
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast
from unittest.mock import Mock, patch

import paramiko
from paramiko.hostkeys import HostKeys

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.ssh.client import (  # noqa: E402
    SSHClient,
    SSHError,
    HostKeyMismatchError,
    _LEGACY_KEX,
    _PTY_WIDTH,
    _SEND_DEADLINE_S,
    _is_retryable_connect_error,
    _paging_more_span,
    _strip_echoed_command,
    apply_ssh_algorithm_policy,
    host_key_fingerprint,
    resolve_known_hosts_path,
    verify_host_key,
)


class _FakeChannel:
    """Minimal channel: queued recv chunks + send capture (page-continue space)."""

    def __init__(self, chunks: list[bytes] | None = None) -> None:
        self._chunks: list[bytes] = list(chunks or [])
        self.closed = False
        self.sent: list[bytes] = []
        self._on_space: list[object] = []

    def recv_ready(self) -> bool:
        return bool(self._chunks)

    def recv(self, _nbytes: int) -> bytes:
        if not self._chunks:
            return b""
        return self._chunks.pop(0)

    def send(self, data: bytes) -> int:
        payload = bytes(data)
        self.sent.append(payload)
        if payload == b" " and self._on_space:
            hook = self._on_space.pop(0)
            if callable(hook):
                hook()
        return len(payload)

    def exit_status_ready(self) -> bool:
        return not self._chunks

    def queue(self, chunk: bytes) -> None:
        self._chunks.append(chunk)


def _unconnected_client(channel: _FakeChannel) -> SSHClient:
    client = SSHClient(
        "192.0.2.1",
        "nmclaw",
        private_key_path=None,
        max_retries=1,
        command_timeout=3.0,
        retry_interval=0.01,
        max_more_pages=20,
    )
    client._channel = cast(paramiko.Channel, channel)
    return client


class TestIncrementalUtf8Receive(unittest.TestCase):
    def test_split_multibyte_char_across_recv_chunks_no_fffd(self) -> None:
        # 中 is UTF-8 e4 b8 ad — split after the first byte so a per-chunk
        # decode(..., errors="replace") would emit U+FFFD on both sides.
        body = "接口描述：核心上联中文"
        prompt = "\n<TEST-SW>\n"
        payload = (body + prompt).encode("utf-8")
        glyph = "中".encode("utf-8")
        split_at = payload.index(glyph) + 1
        self.assertGreater(split_at, 0)
        self.assertLess(split_at, len(payload))
        self.assertNotEqual(payload[:split_at], payload[:split_at].decode("utf-8", errors="replace").encode("utf-8"))

        channel = _FakeChannel([payload[:split_at], payload[split_at:]])
        client = _unconnected_client(channel)
        result = client._read_until_prompt(timeout=3.0)
        self.assertEqual(result, body + prompt)
        self.assertIn("中", result)
        self.assertNotIn("\ufffd", result)
        self.assertIn("<TEST-SW>", result)

    def test_drain_discards_residual_not_prepended(self) -> None:
        channel = _FakeChannel([b"STALE-BANNER\n"])
        client = _unconnected_client(channel)
        client._drain_channel(quiet_ms=80)
        channel.queue(b"fresh-output\n<TEST-SW>\n")
        result = client._read_until_prompt(timeout=3.0)
        self.assertNotIn("STALE-BANNER", result)
        self.assertIn("fresh-output", result)
        client.close()

    def test_drain_resets_decoder_so_leftover_bytes_do_not_desync(self) -> None:
        glyph = "中".encode("utf-8")
        channel = _FakeChannel([glyph[:1]])
        client = _unconnected_client(channel)
        client._drain_channel(quiet_ms=80)
        channel.queue("完整中文\n<TEST-SW>\n".encode("utf-8"))
        result = client._read_until_prompt(timeout=3.0)
        self.assertIn("完整中文", result)
        self.assertNotIn("\ufffd", result)
        client.close()

    def test_more_and_prompt_still_assemble_on_decoded_text(self) -> None:
        channel = _FakeChannel([b"page-one\n ---- More ----"])
        channel._on_space.append(lambda: channel.queue(b"page-two\n<TEST-SW>\n"))
        client = _unconnected_client(channel)
        result = client._read_until_prompt(timeout=3.0)
        self.assertIn("page-one", result)
        self.assertIn("page-two", result)
        self.assertIn("<TEST-SW>", result)
        self.assertNotRegex(result, r"-{2,}\s*More")
        self.assertIn(b" ", channel.sent)


class TestConnectRetryClassification(unittest.TestCase):
    def _client(self, *, key: Path | None, retries: int = 3) -> SSHClient:
        return SSHClient(
            "192.0.2.8",
            "nmclaw",
            private_key_path=key,
            max_retries=retries,
            retry_interval=0.05,
            connect_timeout=1.0,
        )

    def test_authentication_exception_is_not_retried(self) -> None:
        client = self._client(key=None, retries=3)
        with (
            patch.object(
                client,
                "_connect_once",
                side_effect=paramiko.AuthenticationException("Authentication failed."),
            ) as once,
            patch("aion.ssh.client.time.sleep") as sleep,
        ):
            with self.assertRaises(SSHError) as ctx:
                client.connect()
        self.assertEqual(once.call_count, 1)
        sleep.assert_not_called()
        self.assertIn("1 attempt", str(ctx.exception))
        self.assertIn("Authentication", str(ctx.exception))

    def test_missing_key_is_not_retried(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "no-such-key"
        client = self._client(key=missing, retries=3)
        with (
            patch.object(client, "_connect_once", wraps=client._connect_once) as once,
            patch("aion.ssh.client.time.sleep") as sleep,
        ):
            with self.assertRaises(SSHError) as ctx:
                client.connect()
        self.assertEqual(once.call_count, 1)
        sleep.assert_not_called()
        self.assertIn("not found", str(ctx.exception).lower())

    def test_unloadable_key_is_not_retried(self) -> None:
        junk = Path(tempfile.mkdtemp()) / "junk_key"
        junk.write_text("not-a-private-key\n", encoding="utf-8")
        client = self._client(key=junk, retries=3)
        with (
            patch.object(client, "_connect_once", wraps=client._connect_once) as once,
            patch("aion.ssh.client.time.sleep") as sleep,
        ):
            with self.assertRaises(SSHError) as ctx:
                client.connect()
        self.assertEqual(once.call_count, 1)
        sleep.assert_not_called()
        self.assertIn("unable to load", str(ctx.exception).lower())

    def test_network_timeout_is_retried(self) -> None:
        client = self._client(key=None, retries=3)
        with (
            patch.object(
                client,
                "_connect_once",
                side_effect=socket.timeout("timed out"),
            ) as once,
            patch("aion.ssh.client.time.sleep") as sleep,
        ):
            with self.assertRaises(SSHError) as ctx:
                client.connect()
        self.assertEqual(once.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertIn("3 attempt", str(ctx.exception))

    def test_tcp_connect_ssherror_is_retried(self) -> None:
        client = self._client(key=None, retries=3)
        wrapped = SSHError("TCP connect failed to 192.0.2.8:22: [Errno 111] Connection refused")
        wrapped.__cause__ = OSError(111, "Connection refused")
        with (
            patch.object(client, "_connect_once", side_effect=wrapped) as once,
            patch("aion.ssh.client.time.sleep") as sleep,
        ):
            with self.assertRaises(SSHError):
                client.connect()
        self.assertEqual(once.call_count, 3)
        self.assertEqual(sleep.call_count, 2)


class TestHostKeyVerification(unittest.TestCase):
    """Drive shipped verify_host_key / retry classification (temp known_hosts)."""

    def _tmp_known_hosts(self) -> Path:
        return Path(tempfile.mkdtemp()) / "known_hosts"

    def test_match_known_host_continues(self) -> None:
        path = self._tmp_known_hosts()
        key = paramiko.ECDSAKey.generate()
        first = verify_host_key(
            host="192.0.2.10",
            port=22,
            remote_key=key,
            known_hosts_path=path,
        )
        self.assertEqual(first, "tofu")
        second = verify_host_key(
            host="192.0.2.10",
            port=22,
            remote_key=key,
            known_hosts_path=path,
        )
        self.assertEqual(second, "match")
        # second call must not append another line
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1)

    def test_mismatch_raises_and_names_host(self) -> None:
        path = self._tmp_known_hosts()
        key_a = paramiko.ECDSAKey.generate()
        key_b = paramiko.ECDSAKey.generate()
        verify_host_key(
            host="192.0.2.11",
            port=22,
            remote_key=key_a,
            known_hosts_path=path,
        )
        with self.assertRaises(HostKeyMismatchError) as ctx:
            verify_host_key(
                host="192.0.2.11",
                port=22,
                remote_key=key_b,
                known_hosts_path=path,
            )
        msg = str(ctx.exception)
        self.assertIn("192.0.2.11", msg)
        self.assertIn("host key verification failed", msg.lower())
        self.assertFalse(_is_retryable_connect_error(ctx.exception))

    def test_missing_host_tofu_writes_matching_type_and_fingerprint(self) -> None:
        path = self._tmp_known_hosts()
        key = paramiko.ECDSAKey.generate()
        result = verify_host_key(
            host="192.0.2.12",
            port=22,
            remote_key=key,
            known_hosts_path=path,
        )
        self.assertEqual(result, "tofu")
        self.assertTrue(path.is_file())
        text = path.read_text(encoding="utf-8")
        self.assertIn("192.0.2.12", text)
        self.assertIn(key.get_name(), text)
        stored = HostKeys(str(path))
        self.assertTrue(stored.check("192.0.2.12", key))
        reloaded = stored.lookup("192.0.2.12")
        assert reloaded is not None
        self.assertEqual(
            host_key_fingerprint(key),
            host_key_fingerprint(reloaded[key.get_name()]),
        )

    def test_tofu_append_after_line_without_newline_keeps_file_loadable(self) -> None:
        """LAN-172: a hand-edited file ending without a newline was glued to the new entry."""
        path = self._tmp_known_hosts()
        old = paramiko.RSAKey.generate(2048)
        new = paramiko.ECDSAKey.generate()
        path.write_text(f"192.0.2.20 ssh-rsa {old.get_base64()}", encoding="utf-8")
        self.assertEqual(verify_host_key(host="192.0.2.21", port=22, remote_key=new, known_hosts_path=path), "tofu")
        self.assertEqual(verify_host_key(host="192.0.2.20", port=22, remote_key=old, known_hosts_path=path), "match")
        self.assertEqual(verify_host_key(host="192.0.2.21", port=22, remote_key=new, known_hosts_path=path), "match")
        self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)

    def test_unparseable_known_hosts_names_the_line_and_is_not_retried(self) -> None:
        path = self._tmp_known_hosts()
        key = paramiko.RSAKey.generate(2048)
        path.write_text(
            f"# comment\n192.0.2.30 ssh-rsa {key.get_base64()}192.0.2.31 ssh-rsa {key.get_base64()}\n",
            encoding="utf-8",
        )
        with self.assertRaises(SSHError) as ctx:
            verify_host_key(host="192.0.2.30", port=22, remote_key=key, known_hosts_path=path)
        self.assertNotIsInstance(ctx.exception, HostKeyMismatchError)
        self.assertIn("line 2", str(ctx.exception))
        self.assertFalse(_is_retryable_connect_error(ctx.exception))

    def test_mismatch_is_not_retried_by_connect(self) -> None:
        client = SSHClient(
            "192.0.2.8",
            "nmclaw",
            private_key_path=None,
            max_retries=3,
            retry_interval=0.05,
            known_hosts_path=self._tmp_known_hosts(),
        )
        mismatch = HostKeyMismatchError(
            "SSH host key verification failed for 192.0.2.8:22: "
            "remote key does not match known_hosts"
        )
        with (
            patch.object(client, "_connect_once", side_effect=mismatch) as once,
            patch("aion.ssh.client.time.sleep") as sleep,
        ):
            with self.assertRaises(SSHError) as ctx:
                client.connect()
        self.assertEqual(once.call_count, 1)
        sleep.assert_not_called()
        self.assertIn("192.0.2.8", str(ctx.exception))

    def test_default_known_hosts_path_is_user_ssh(self) -> None:
        expected = Path.home() / ".ssh" / "known_hosts"
        self.assertEqual(resolve_known_hosts_path(None), expected)
        self.assertEqual(resolve_known_hosts_path(""), expected)
        self.assertEqual(resolve_known_hosts_path("~/.ssh/known_hosts"), expected)


class TestLegacyAlgorithmPolicy(unittest.TestCase):
    """Instance-only legacy apply; class preferred lists must stay unchanged."""

    def _class_prefs(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        transport_cls = cast(Any, paramiko.Transport)
        return (
            tuple(getattr(transport_cls, "_preferred_kex", ()) or ()),
            tuple(getattr(transport_cls, "_preferred_keys", ()) or ()),
        )

    def test_legacy_enabled_appends_sha1_modern_first_instance_only(self) -> None:
        before_kex, before_keys = self._class_prefs()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            transport = paramiko.Transport(sock)
            try:
                apply_ssh_algorithm_policy(transport, allow_legacy=True)
                offered = list(transport.get_security_options().kex)
                legacy_indexes = [
                    i for i, name in enumerate(offered) if name in _LEGACY_KEX
                ]
                self.assertTrue(legacy_indexes)
                self.assertGreater(legacy_indexes[0], 0)
                for algo in _LEGACY_KEX:
                    if algo in getattr(paramiko.Transport, "_kex_info", {}):
                        self.assertIn(algo, offered)
                disabled = transport.disabled_algorithms or {}
                self.assertIn("rsa-sha2-256", disabled.get("pubkeys", []))
            finally:
                transport.close()
        finally:
            sock.close()
        after_kex, after_keys = self._class_prefs()
        self.assertEqual(after_kex, before_kex)
        self.assertEqual(after_keys, before_keys)

    def test_legacy_disabled_offers_no_sha1_and_keeps_rsa_sha2(self) -> None:
        before_kex, before_keys = self._class_prefs()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            transport = paramiko.Transport(sock)
            try:
                apply_ssh_algorithm_policy(transport, allow_legacy=False)
                offered = list(transport.get_security_options().kex)
                for algo in _LEGACY_KEX:
                    self.assertNotIn(algo, offered)
                disabled = transport.disabled_algorithms or {}
                self.assertNotIn("rsa-sha2-256", disabled.get("pubkeys", []))
            finally:
                transport.close()
        finally:
            sock.close()
        after_kex, after_keys = self._class_prefs()
        self.assertEqual(after_kex, before_kex)
        self.assertEqual(after_keys, before_keys)

    def test_legacy_enabled_connect_path_restores_class_preferences(self) -> None:
        before_kex, before_keys = self._class_prefs()
        tmp_hosts = Path(tempfile.mkdtemp()) / "known_hosts"
        key_dir = Path(tempfile.mkdtemp())
        key_path = key_dir / "id_test"
        pkey = paramiko.ECDSAKey.generate()
        pkey.write_private_key_file(str(key_path))
        client = SSHClient(
            "192.0.2.8",
            "nmclaw",
            private_key_path=key_path,
            allow_legacy_algorithms=True,
            known_hosts_path=tmp_hosts,
            max_retries=1,
            connect_timeout=1.0,
        )
        with (
            patch("aion.ssh.client.socket.create_connection") as conn,
            patch.object(
                paramiko.Transport,
                "start_client",
                side_effect=paramiko.SSHException("handshake failed"),
            ),
        ):
            fake_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            conn.return_value = fake_sock
            with self.assertRaises(SSHError):
                client.connect()
        after_kex, after_keys = self._class_prefs()
        self.assertEqual(after_kex, before_kex)
        self.assertEqual(after_keys, before_keys)


class _Clock:
    """Deterministic clock for idle-timeout / send-deadline tests."""

    def __init__(self, t: float = 0.0) -> None:
        self.t = t

    def time(self) -> float:
        return self.t

    def sleep(self, dt: float) -> None:
        self.t += dt


class _ScheduledChannel(_FakeChannel):
    """Chunks become readable at absolute clock times."""

    def __init__(self, clock: _Clock, events: list[tuple[float, bytes]]) -> None:
        super().__init__([])
        self._clock = clock
        self._events = list(events)

    def recv_ready(self) -> bool:
        return bool(self._events) and self._clock.t >= self._events[0][0]

    def recv(self, _nbytes: int) -> bytes:
        if not self.recv_ready():
            return b""
        _when, chunk = self._events.pop(0)
        return chunk

    def exit_status_ready(self) -> bool:
        return not self._events


# CSI cursor-back, backspace, page-continue space, CR. No command body.
_PAGING_ECHO = b"\x08\x08\x1b[16D \r"


class _PagingEchoChannel(_FakeChannel):
    """After the initial page, each space is answered with paging echo only."""

    def __init__(self, first: bytes, echo: bytes = _PAGING_ECHO) -> None:
        super().__init__([first])
        self._echo = echo
        self.echoes_delivered = 0

    def recv(self, _nbytes: int) -> bytes:
        chunk = super().recv(_nbytes)
        if chunk == self._echo:
            self.echoes_delivered += 1
        return chunk

    def send(self, data: bytes) -> int:
        payload = bytes(data)
        self.sent.append(payload)
        if payload == b" ":
            self._chunks.append(self._echo)
        return len(payload)

    def exit_status_ready(self) -> bool:
        return False


class _SlowConfigChannel(_ScheduledChannel):
    """Scheduled body, plus an immediate paging echo on each page-continue space."""

    def __init__(self, clock: _Clock, events: list[tuple[float, bytes]]) -> None:
        super().__init__(clock, events)
        self._echoes: list[bytes] = []
        self.echoes_delivered = 0

    def recv_ready(self) -> bool:
        return bool(self._echoes) or super().recv_ready()

    def recv(self, _nbytes: int) -> bytes:
        if self._echoes:
            self.echoes_delivered += 1
            return self._echoes.pop(0)
        return super().recv(_nbytes)

    def send(self, data: bytes) -> int:
        payload = bytes(data)
        self.sent.append(payload)
        if payload == b" ":
            self._echoes.append(_PAGING_ECHO)
        return len(payload)

    def exit_status_ready(self) -> bool:
        return False


class TestSessionLayerP2(unittest.TestCase):
    """K3-P2: idle timeout, prompt/More tail window, drain, echo, send, socket."""

    def test_idle_timeout_refreshes_when_data_arrives(self) -> None:
        clock = _Clock(0.0)
        channel = _ScheduledChannel(
            clock,
            [
                (0.0, b"part-one\n"),
                (0.25, b"part-two\n"),
                (0.50, b"<TEST-SW>\n"),
            ],
        )
        client = _unconnected_client(channel)
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            result = client._read_until_prompt(timeout=0.40)
        self.assertIn("part-one", result)
        self.assertIn("part-two", result)
        self.assertIn("<TEST-SW>", result)
        self.assertGreater(clock.t, 0.40)

    def test_idle_timeout_fires_when_stream_stalls(self) -> None:
        clock = _Clock(0.0)
        channel = _ScheduledChannel(clock, [(0.0, b"partial-without-prompt\n")])
        client = _unconnected_client(channel)
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._read_until_prompt(timeout=0.20)
        self.assertIn("idle-timed out", str(ctx.exception))
        self.assertIn("partial-without-prompt", ctx.exception.partial or "")
        self.assertIn("buffered=", str(ctx.exception))

    def test_paging_echo_does_not_refresh_idle_timeout(self) -> None:
        # After More, only control/space echo. Fail near the idle limit, not
        # after max_more_pages nudges plus another idle window.
        # Clock starts above 0: last_more_at > 0 is how the nudge path arms.
        clock = _Clock(1000.0)
        timeout = 1.0
        channel = _PagingEchoChannel(b"hostname test\n ---- More ----")
        client = _unconnected_client(channel)
        client.max_more_pages = 40
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._read_until_prompt(timeout=timeout)
        message = str(ctx.exception)
        elapsed = clock.t - 1000.0
        self.assertIn("idle-timed out", message)
        self.assertNotIn("Exceeded max More pages", message)
        self.assertGreater(elapsed, timeout)
        self.assertLess(elapsed, timeout + 0.5)
        self.assertLess(elapsed, client.max_more_pages * 0.6)
        spaces = [item for item in channel.sent if item == b" "]
        self.assertGreaterEqual(len(spaces), 2)
        self.assertLess(len(spaces), client.max_more_pages)
        self.assertGreaterEqual(channel.echoes_delivered, 2)
        self.assertIn("hostname test", ctx.exception.partial or "")

    def test_slow_continuous_config_finishes_past_idle_window(self) -> None:
        # Body keeps arriving inside the idle window. Elapsed time may pass
        # the idle limit; there is no wall-clock cap. Paging echo between
        # pages must not abort the read.
        clock = _Clock(0.0)
        timeout = 0.50
        gap = 0.35
        lines = [
            (
                f" ip route-static 10.0.{i}.0 255.255.255.0 192.0.2.1 "
                f"description lan107-{i}\n"
            )
            for i in range(80)
        ]
        events: list[tuple[float, bytes]] = [
            (0.0, ("".join(lines[:8]) + " ---- More ----").encode())
        ]
        index = 8
        step = 1
        while index < len(lines):
            events.append((step * gap, "".join(lines[index : index + 8]).encode()))
            index += 8
            step += 1
        events.append((step * gap, b"<TEST-SW>\n"))
        self.assertGreater(events[-1][0], timeout)
        self.assertLess(gap, timeout)

        channel = _SlowConfigChannel(clock, events)
        client = _unconnected_client(channel)
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            result = client._read_until_prompt(timeout=timeout)
        self.assertGreater(clock.t, timeout)
        self.assertGreater(clock.t, events[-1][0])
        for i in range(80):
            self.assertIn(f"lan107-{i}", result)
        self.assertIn("<TEST-SW>", result)
        self.assertNotRegex(result, r"-{2,}\s*More")
        self.assertGreaterEqual(channel.echoes_delivered, 1)

    def test_more_in_body_is_not_stripped_or_paged(self) -> None:
        payload = "log: user wrote --More-- in the remark\n<TEST-SW>\n"
        channel = _FakeChannel([payload.encode("utf-8")])
        client = _unconnected_client(channel)
        result = client._read_until_prompt(timeout=3.0)
        self.assertIn("--More--", result)
        self.assertEqual(channel.sent, [])
        cleaned = client._clean_output(result, "display logbuffer")
        self.assertIn("--More--", cleaned)

    def test_tail_more_still_requests_next_page(self) -> None:
        self.assertIsNotNone(_paging_more_span("page\n ---- More ----"))
        self.assertIsNone(_paging_more_span("log --More-- then more words\n"))

    def test_echo_substring_is_not_dropped(self) -> None:
        client = _unconnected_client(_FakeChannel())
        raw = "Info: display version is disabled\nkept-line\n<TEST-SW>\n"
        out = client._clean_output(raw, "display version")
        self.assertIn("Info: display version is disabled", out)
        self.assertIn("kept-line", out)

    def test_echo_exact_and_wrapped_pty_width(self) -> None:
        client = _unconnected_client(_FakeChannel())
        cmd = "x" * (_PTY_WIDTH + 50)
        wrapped = ("x" * _PTY_WIDTH) + "\n" + ("x" * 50) + "\nconfig-line\n<TEST-SW>\n"
        out = client._clean_output(wrapped, cmd)
        self.assertIn("config-line", out)
        self.assertNotIn("x" * 20, out)
        exact = "display version\nVRP 8\n<TEST-SW>\n"
        out2 = client._clean_output(exact, "display version")
        self.assertIn("VRP 8", out2)
        self.assertNotIn("display version", out2)
        self.assertEqual(
            _strip_echoed_command(["display version", "body"], "display version"),
            ["body"],
        )

    def test_send_retries_socket_timeout_until_success(self) -> None:
        class _FlakySend(_FakeChannel):
            def __init__(self) -> None:
                super().__init__([])
                self.fails_left = 3

            def send(self, data: bytes) -> int:
                if self.fails_left > 0:
                    self.fails_left -= 1
                    raise socket.timeout("timed out")
                return super().send(data)

        channel = _FlakySend()
        client = _unconnected_client(channel)
        client._send_bytes(b"hello\n")
        self.assertEqual(b"".join(channel.sent), b"hello\n")

    def test_send_deadline_still_raises_on_persistent_timeout(self) -> None:
        class _AlwaysTimeout(_FakeChannel):
            def send(self, data: bytes) -> int:
                raise socket.timeout("timed out")

        clock = _Clock(0.0)
        client = _unconnected_client(_AlwaysTimeout())
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._send_bytes(b"hello\n")
        self.assertIn("Timed out sending", str(ctx.exception))
        self.assertGreaterEqual(clock.t, _SEND_DEADLINE_S)

    def test_transport_constructor_error_closes_socket(self) -> None:
        client = SSHClient(
            "192.0.2.1",
            "nmclaw",
            private_key_path=None,
            max_retries=1,
            connect_timeout=1.0,
        )
        fake_sock = Mock()
        with (
            patch("aion.ssh.client.socket.create_connection", return_value=fake_sock),
            patch(
                "aion.ssh.client.paramiko.Transport",
                side_effect=RuntimeError("transport init failed"),
            ),
        ):
            with self.assertRaises(RuntimeError):
                client._open_transport()
        fake_sock.close.assert_called()


if __name__ == "__main__":
    unittest.main()
