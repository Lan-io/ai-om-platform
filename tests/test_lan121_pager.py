"""LAN-121: DPtech pager erase must finish the read, not idle out.

The stored failure trailer is 595 bytes after ``--More(CTRL+C break)--``:
one trailing column of the 24-column pager field, 24 backspaces, 24 spaces,
24 backspaces, an angle-bracket prompt padded to the 200-column PTY, then a
200-space line and 119 spaces. The marker therefore ends outside the 512-byte
tail window. The raw line still contains the marker, so a check that does not
apply backspaces misses the redrawn prompt and waits until the idle timeout.

This module feeds that sequence to the real reader with a fake clock. It does
not open a socket and does not use production configuration text.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import cast
from unittest.mock import patch

import paramiko

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.ssh.client import (  # noqa: E402
    SSHClient,
    SSHError,
    _consume_paging_more,
    _looks_like_prompt,
    _paging_more_span,
)

# 22-character token. The displayed field is 24 columns: one space, the token,
# one space. 24 backspaces erase that field. Not a production hostname.
_MORE = "--More(CTRL+C break)--"
_PROMPT = "<LAB-SW>"
_PTY = 200
_WIDE = "Z" * 900
_BODY = (
    "description synthetic-marker-keep\n"
    "<kept-token>\n"
    "remark --More-- stays in the sentence\n"
    "note show running-config is text\n"
    f"{_WIDE}\n"
)


def _erase_trailer() -> str:
    """595 bytes after the pager token. Matches the stored failure distance."""
    assert len(_MORE) == 22
    prompt_field = (_PROMPT + (" " * _PTY))[:_PTY]
    assert len(prompt_field) == _PTY
    trailer = (
        " "
        + ("\b" * 24)
        + (" " * 24)
        + ("\b" * 24)
        + prompt_field
        + "\n"
        + (" " * _PTY)
        + "\n"
        + (" " * 119)
        + "\n"
    )
    assert len(trailer) == 595
    return trailer


def _erased_pager_text() -> str:
    # Leading space is the left column of the 24-column pager field.
    return _BODY + " " + _MORE + _erase_trailer()


class _Clock:
    def __init__(self, t: float = 0.0) -> None:
        self.t = t

    def time(self) -> float:
        return self.t

    def sleep(self, dt: float) -> None:
        self.t += dt


class _FakeChannel:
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


def _client(channel: _FakeChannel) -> SSHClient:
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


def _read(channel: _FakeChannel, *, timeout: float = 1.0) -> tuple[SSHClient, _Clock, str]:
    clock = _Clock()
    client = _client(channel)
    with (
        patch("aion.ssh.client.time.time", clock.time),
        patch("aion.ssh.client.time.sleep", clock.sleep),
    ):
        result = client._read_until_prompt(timeout=timeout)
    return client, clock, result


class TestLan121PagerErase(unittest.TestCase):
    def test_erased_pager_outside_512_finishes_without_a_space(self) -> None:
        text = _erased_pager_text()
        marker_end = text.rfind(_MORE) + len(_MORE)
        self.assertEqual(len(text) - marker_end, 595)
        self.assertGreater(len(text) - marker_end, 512)
        self.assertNotIn(_MORE, text[-512:])
        # The old tail scan does not see an active pager. The raw line still
        # holds the marker; only the display form is a prompt.
        self.assertIsNone(_paging_more_span(text))
        marker_line = next(line for line in text.split("\n") if _MORE in line)
        self.assertIn("\b", marker_line)
        self.assertIn(_PROMPT, marker_line)
        self.assertIsNone(_consume_paging_more(text))
        self.assertTrue(_looks_like_prompt(text))

        channel = _FakeChannel([text.encode("utf-8")])
        client, clock, result = _read(channel, timeout=1.0)
        self.assertLess(clock.t, 1.0)
        self.assertEqual(channel.sent, [])
        self.assertIn(_MORE, result)
        self.assertIn("\b", result)
        cleaned = client._clean_output(result, "show running-config")
        self._assert_body_kept(cleaned)

    def test_genuine_pager_still_sends_one_space(self) -> None:
        cases = (
            b"page-one\n--More(CTRL+C break)--",
            b"page-one\n ---- More ----",
        )
        for first in cases:
            with self.subTest(first=first):
                channel = _FakeChannel([first])
                channel._on_space.append(
                    lambda ch=channel: ch._chunks.append(b"page-two\n<LAB-SW>\n")
                )
                _client_obj, _clock, result = _read(channel, timeout=1.0)
                self.assertEqual(channel.sent, [b" "])
                self.assertIn("page-one", result)
                self.assertIn("page-two", result)
                self.assertIn("<LAB-SW>", result)
                self.assertNotRegex(result, r"-{2,}\s*More")

    def test_erase_split_across_ready_chunks_does_not_page(self) -> None:
        text = _erased_pager_text()
        raw = text.encode("utf-8")
        marker_end = text.rfind(_MORE) + len(_MORE)
        backspace_at = text.index("\b", marker_end) + 10
        prompt_at = text.index(_PROMPT, marker_end) + 3
        cuts = (marker_end, backspace_at, prompt_at)
        chunks: list[bytes] = []
        prev = 0
        for cut in cuts:
            chunks.append(raw[prev:cut])
            prev = cut
        chunks.append(raw[prev:])
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(chunks))

        whole = _FakeChannel([raw])
        whole_client, _, whole_result = _read(whole, timeout=1.0)
        split = _FakeChannel(chunks)
        split_client, _, split_result = _read(split, timeout=1.0)
        self.assertEqual(split.sent, [])
        self.assertEqual(
            split_client._clean_output(split_result, "show running-config"),
            whole_client._clean_output(whole_result, "show running-config"),
        )
        self._assert_body_kept(
            split_client._clean_output(split_result, "show running-config")
        )

    def test_textual_pager_token_is_not_a_pager_or_a_prompt(self) -> None:
        stalled = (
            "alpha\n"
            "--More(CTRL+C break)--\n"
            "beta\n"
        ).encode("utf-8")
        channel = _FakeChannel([stalled])
        client = _client(channel)
        clock = _Clock()
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._read_until_prompt(timeout=0.25)
        self.assertIn("idle-timed out", str(ctx.exception))
        partial = ctx.exception.partial or ""
        self.assertIn("alpha", partial)
        self.assertIn("beta", partial)
        self.assertIn(_MORE, partial)
        self.assertEqual(channel.sent, [])
        self.assertLess(clock.t, 1.0)

        finished = stalled.decode("utf-8") + "<LAB-SW>\n"
        ok_channel = _FakeChannel([finished.encode("utf-8")])
        ok_client, _, result = _read(ok_channel, timeout=1.0)
        self.assertEqual(ok_channel.sent, [])
        cleaned = ok_client._clean_output(result, "show running-config")
        self.assertIn("alpha", cleaned)
        self.assertIn("beta", cleaned)
        self.assertIn(_MORE, cleaned)
        self.assertNotIn("<LAB-SW>", cleaned)

    def test_existing_prompt_patterns_still_finish(self) -> None:
        prompts = ("<LAB-SW>", "[LAB-SW]", "lab-sw#", "lab-sw>")
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                raw = f"kept-line\n{prompt}\n"
                channel = _FakeChannel([raw.encode("utf-8")])
                client, clock, result = _read(channel, timeout=1.0)
                self.assertLess(clock.t, 1.0)
                self.assertEqual(channel.sent, [])
                self.assertIn("kept-line", result)
                cleaned = client._clean_output(result, "display version")
                self.assertIn("kept-line", cleaned)
                self.assertNotIn(prompt, cleaned)

    def test_quiet_wait_renders_the_screen_once(self) -> None:
        """Unchanged buffer must not re-render on every 20ms poll."""
        import aion.ssh.client as ssh_client

        real = ssh_client._terminal_visible
        calls = 0

        def _counting(text: str) -> str:
            nonlocal calls
            calls += 1
            return real(text)

        channel = _FakeChannel([b"kept-line\n<LAB-SW>\n"])
        client = _client(channel)
        clock = _Clock()
        with (
            patch("aion.ssh.client._terminal_visible", _counting),
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            result = client._read_until_prompt(timeout=1.0)
        self.assertIn("kept-line", result)
        self.assertGreaterEqual(clock.t, 0.15)
        self.assertLess(clock.t, 1.0)
        self.assertEqual(calls, 1)

        calls = 0

        class _LaterChunk(_FakeChannel):
            def __init__(self, clock: _Clock) -> None:
                super().__init__([b"part-one\n"])
                self._clock = clock
                self._queued = False

            def recv_ready(self) -> bool:
                if not self._queued and self._clock.t >= 0.20:
                    self._chunks.append(b"part-two\n")
                    self._queued = True
                return bool(self._chunks)

        later = _LaterChunk(clock)
        clock.t = 0.0
        later_client = _client(later)
        with (
            patch("aion.ssh.client._terminal_visible", _counting),
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                later_client._read_until_prompt(timeout=0.30)
        partial = ctx.exception.partial or ""
        self.assertIn("part-one", partial)
        self.assertIn("part-two", partial)
        self.assertGreater(clock.t, 0.50)
        self.assertEqual(calls, 2)

    def test_stall_without_prompt_still_returns_partial(self) -> None:
        channel = _FakeChannel([b"partial-without-prompt\n"])
        client = _client(channel)
        clock = _Clock()
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._read_until_prompt(timeout=0.20)
        self.assertIn("idle-timed out", str(ctx.exception))
        self.assertIn("partial-without-prompt", ctx.exception.partial or "")
        self.assertEqual(channel.sent, [])
        self.assertGreater(clock.t, 0.20)

    def _assert_body_kept(self, cleaned: str) -> None:
        self.assertIn("description synthetic-marker-keep", cleaned)
        self.assertIn("<kept-token>", cleaned)
        self.assertIn("remark --More-- stays in the sentence", cleaned)
        self.assertIn("note show running-config is text", cleaned)
        self.assertIn(_WIDE, cleaned)
        self.assertNotIn(_MORE, cleaned)
        self.assertNotIn(_PROMPT, cleaned)
        self.assertNotIn("\b", cleaned)
        self.assertNotIn("\x1b", cleaned)


if __name__ == "__main__":
    unittest.main()
