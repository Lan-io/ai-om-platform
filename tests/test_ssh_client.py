"""SSH session receive decode and connect-retry classification (no live devices)."""

from __future__ import annotations

import socket
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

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
    _is_retryable_connect_error,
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

    def test_drain_then_read_keeps_decoder_state(self) -> None:
        body = "配置备份：中文接口"
        prompt = "\n<TEST-SW>\n"
        payload = (body + prompt).encode("utf-8")
        glyph = "中".encode("utf-8")
        split_at = payload.index(glyph) + 1
        channel = _FakeChannel([payload[:split_at]])
        client = _unconnected_client(channel)
        client._drain_channel(quiet_ms=80)
        channel.queue(payload[split_at:])
        result = client._read_until_prompt(timeout=3.0)
        self.assertIn(body, result)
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


if __name__ == "__main__":
    unittest.main()
