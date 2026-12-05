"""LAN-132: an erased pager must not hide the redrawn prompt.

The misread is generic. The raw tail still contains a More token about 595
bytes before the end: one trailing column of the 24-column pager field, 24
backspaces, 24 spaces, 24 backspaces, then an angle-bracket prompt padded to
the 200-column PTY. ``_paging_more_span`` only scans the last 512 raw bytes, so
it does not see that token and does not send a space. ``_looks_like_prompt``
used to inspect the raw line, where the More text is still present, and reject
the prompt. The read then waited out the idle timeout.

Judgment has to use the visible screen. Backspace, DEL, CR, and CSI cursor
motion overwrite cells. The raw buffer stays intact when the pager was only
erased. A marker that is still visible at the tail still gets one space.

Synthetic bytes and a fake channel only. No socket and no device.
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
    _Screen,
    _consume_paging_more,
    _looks_like_prompt,
    _paging_more_span,
    _terminal_visible,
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


class _ControlFlood(_FakeChannel):
    """Control-only echoes stay ready. Each recv advances the fake clock.

    Past one second the recv raises, so a drain that ignores the idle deadline
    fails the test instead of hanging.
    """

    def __init__(self, clock: _Clock, step: float) -> None:
        super().__init__([])
        self._clock = clock
        self._step = step
        self.reads = 0

    def recv_ready(self) -> bool:
        return True

    def recv(self, _nbytes: int) -> bytes:
        self.reads += 1
        self._clock.t += self._step
        if self._clock.t > 1.0:
            raise RuntimeError("idle drain did not stop")
        return b"\x08\x08\x1b[16D \r"

    def exit_status_ready(self) -> bool:
        return False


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


class TestLan132PagerErase(unittest.TestCase):
    def test_visible_screen_overwrites_the_erased_marker(self) -> None:
        text = _erased_pager_text()
        visible = _terminal_visible(text)
        self.assertNotIn(_MORE, visible)
        self.assertIn(_PROMPT, visible)
        self.assertIn(_WIDE, visible)
        self.assertIn("--More-- stays in the sentence", visible)
        # Deleting the backspace characters, without overwrite, keeps the marker.
        deleted = text.replace("\b", "")
        self.assertIn(_MORE, deleted)

    def test_erased_pager_outside_512_finishes_without_a_space(self) -> None:
        text = _erased_pager_text()
        marker_end = text.rfind(_MORE) + len(_MORE)
        self.assertEqual(len(text) - marker_end, 595)
        self.assertGreater(len(text) - marker_end, 512)
        self.assertNotIn(_MORE, text[-512:])
        # The raw tail scan does not see an active pager. The raw line still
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
        # Erase-only: the returned buffer is still the raw receive, not a
        # rewritten screen. Cleanup renders it for the saved command text.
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

    def test_multiple_pages_finish_with_one_space_each(self) -> None:
        channel = _FakeChannel([b"page-one\n---- More ----"])
        rest = [
            b"page-two\n--More(CTRL+C break)--",
            b"page-three\n<LAB-SW>\n",
        ]

        def _feed() -> None:
            if rest:
                channel._chunks.append(rest.pop(0))

        channel._on_space.extend([_feed, _feed])
        _client_obj, clock, result = _read(channel, timeout=1.0)
        self.assertLess(clock.t, 1.0)
        self.assertEqual(channel.sent, [b" ", b" "])
        self.assertIn("page-one", result)
        self.assertIn("page-two", result)
        self.assertIn("page-three", result)
        self.assertNotRegex(result, r"-{2,}\s*More")
        self.assertIn("<LAB-SW>", result)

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

    def test_long_config_body_waits_for_the_real_prompt(self) -> None:
        lines = [f"line-{i} ordinary-config-text" for i in range(300)]
        tail = [f"tail-{i} still-body" for i in range(40)]
        raw = "\n".join(lines) + "\n<kept-token>\n" + "\n".join(tail) + "\n<LAB-SW>\n"
        channel = _FakeChannel([raw.encode("utf-8")])
        client, clock, result = _read(channel, timeout=1.0)
        self.assertLess(clock.t, 1.0)
        self.assertEqual(channel.sent, [])
        self.assertIn("<kept-token>", result)
        self.assertIn("line-0 ", result)
        self.assertIn("line-299 ", result)
        self.assertIn("tail-0 ", result)
        self.assertIn("tail-39 ", result)
        cleaned = client._clean_output(result, "show running-config")
        self.assertIn("<kept-token>", cleaned)
        self.assertIn("line-299 ordinary-config-text", cleaned)
        self.assertNotIn("<LAB-SW>", cleaned)

    def test_slow_growing_config_is_not_an_early_prompt(self) -> None:
        # A prompt-shaped line sits outside the 512-character tail. Later body
        # arrives inside the idle window, past the 0.15s quiet wait. The read
        # must keep going until the real prompt.
        timeout = 0.50
        gap = 0.35
        early = "<kept-token>\n" + ("Q" * 600) + "\nmarker-early still growing\n"
        self.assertGreater(len(early) - len("marker-early still growing\n"), 512)
        lines = [
            (
                f" ip route-static 10.1.{i}.0 255.255.255.0 192.0.2.1 "
                f"description marker-{i}\n"
            )
            for i in range(16)
        ]
        events: list[tuple[float, bytes]] = [(0.0, early.encode("utf-8"))]
        for step in range(2):
            chunk = "".join(lines[step * 8 : (step + 1) * 8])
            events.append(((step + 1) * gap, chunk.encode("utf-8")))
        events.append((3 * gap, b"<LAB-SW>\n"))
        self.assertGreater(events[-1][0], timeout)
        self.assertLess(gap, timeout)

        clock = _Clock()
        channel = _ScheduledChannel(clock, events)
        client = _client(channel)
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            result = client._read_until_prompt(timeout=timeout)
        self.assertGreater(clock.t, timeout)
        self.assertGreater(clock.t, events[-1][0])
        self.assertEqual(channel.sent, [])
        self.assertIn("<kept-token>", result)
        self.assertIn("marker-early still growing", result)
        for i in range(16):
            self.assertIn(f"marker-{i}", result)
        self.assertIn("<LAB-SW>", result)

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

    def test_quiet_wait_does_not_refeed_the_screen(self) -> None:
        """Unchanged buffer must not be applied again on every 20ms poll."""
        import aion.ssh.client as ssh_client

        real = ssh_client._Screen.feed
        lengths: list[int] = []

        def _counting(this: _Screen, text: str) -> None:
            lengths.append(len(text))
            real(this, text)

        channel = _FakeChannel([b"kept-line\n<LAB-SW>\n"])
        client = _client(channel)
        clock = _Clock()
        with (
            patch.object(ssh_client._Screen, "feed", _counting),
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            result = client._read_until_prompt(timeout=1.0)
        self.assertIn("kept-line", result)
        self.assertGreaterEqual(clock.t, 0.15)
        self.assertLess(clock.t, 1.0)
        self.assertEqual(lengths, [len("kept-line\n<LAB-SW>\n")])

        lengths.clear()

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
            patch.object(ssh_client._Screen, "feed", _counting),
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                later_client._read_until_prompt(timeout=0.30)
        partial = ctx.exception.partial or ""
        self.assertIn("part-one", partial)
        self.assertIn("part-two", partial)
        self.assertGreater(clock.t, 0.50)
        self.assertEqual(lengths, [len("part-one\n"), len("part-two\n")])

    def test_control_flood_still_hits_the_idle_timeout(self) -> None:
        clock = _Clock()
        channel = _ControlFlood(clock, 0.05)
        client = _client(channel)
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._read_until_prompt(timeout=0.25)
        self.assertIn("idle-timed out", str(ctx.exception))
        self.assertIsNotNone(ctx.exception.partial)
        self.assertGreater(clock.t, 0.25)
        self.assertLess(clock.t, 1.0)
        self.assertLess(channel.reads, 40)
        self.assertEqual(channel.sent, [])

    def test_split_feeds_match_one_render(self) -> None:
        parts = ["AB", "CD\b\bXY", "\n", "\x1b", "[4D", "abcd", "\r", "Z"]
        screen = _Screen()
        for part in parts:
            screen.feed(part)
        self.assertEqual(screen.render(), _terminal_visible("".join(parts)))
        self.assertEqual(_terminal_visible("ABCD\b\bXY"), "ABXY")

    def test_many_slow_chunks_feed_only_the_new_text(self) -> None:
        import aion.ssh.client as ssh_client

        pieces: list[str] = []
        for i in range(30):
            if i == 7:
                pieces.append("abcd\b\bXY\n")
            else:
                pieces.append(f"marker-{i:02d} " + ("x" * 60) + "\n")
        pieces.append("<LAB-SW>\n")
        payload = "".join(pieces)
        gap = 0.05
        timeout = 0.40
        events = [
            (index * gap, piece.encode("utf-8")) for index, piece in enumerate(pieces)
        ]
        self.assertGreater(events[-1][0], timeout)
        self.assertLess(gap, timeout)

        walked = 0
        real_feed = ssh_client._Screen.feed

        def _counting(this: _Screen, text: str) -> None:
            nonlocal walked
            walked += len(text)
            real_feed(this, text)

        clock = _Clock()
        channel = _ScheduledChannel(clock, events)
        client = _client(channel)
        with (
            patch.object(ssh_client._Screen, "feed", _counting),
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            result = client._read_until_prompt(timeout=timeout)
        self.assertGreater(clock.t, events[-1][0])
        self.assertLess(clock.t, events[-1][0] + 1.0)
        self.assertEqual(channel.sent, [])
        self.assertIn("marker-00", result)
        self.assertIn("marker-29", result)
        self.assertIn("<LAB-SW>", result)
        self.assertLessEqual(walked, len(payload) + 8)
        self.assertGreater(len(payload) * len(pieces) / 4, walked)
        cleaned = client._clean_output(result, "display current-configuration")
        self.assertIn("abXY", cleaned)
        self.assertNotIn("abcd", cleaned)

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

    def test_internal_pager_pad_does_not_stay_wide_or_collapse(self) -> None:
        """A pad between body lines is an empty line, not 24 spaces or one space."""
        raw = (
            "description synthetic-marker-keep\n"
            + (" " * 24)
            + "\nnext-line\n<LAB-SW>\n"
        )
        channel = _FakeChannel([raw.encode("utf-8")])
        client, _clock, result = _read(channel, timeout=1.0)
        cleaned = client._clean_output(result, "show running-config")
        self.assertEqual(
            cleaned,
            "description synthetic-marker-keep\n\nnext-line\n",
        )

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
        # The 200-column pad and the short pad are trailing whitespace.
        # They must not survive as a wide blank line or as one collapsed space.
        for line in cleaned.split("\n"):
            self.assertEqual(line, line.rstrip(" \t"))
            self.assertNotRegex(line, r"^[ \t]{8,}$")



class TestPromptOnlyAtEnd(unittest.TestCase):
    """LAN-172: a bracketed line in the middle of the output is not the prompt."""

    def test_mid_output_bracket_lines_are_not_a_prompt(self) -> None:
        self.assertFalse(_looks_like_prompt("display alarm\n<banner-line>\n  Slot 1 normal\n"))
        self.assertFalse(_looks_like_prompt("display alarm\nInfo\n[Note]\nmore output text"))

    def test_prompt_on_the_last_line_still_matches(self) -> None:
        self.assertTrue(_looks_like_prompt("output\n<HW-S5720>"))
        self.assertTrue(_looks_like_prompt("output\n[HW-S5720]  "))
        self.assertTrue(_looks_like_prompt("[SLOT 0] text\n<HW-S5720>"))



class _TimedChannel:
    """Chunks become readable at a clock time; a send can schedule a reply."""

    def __init__(self, clock: _Clock) -> None:
        self.clock = clock
        self.queue: list[tuple[float, bytes]] = []
        self.replies: dict[bytes, list[tuple[float, bytes]]] = {}
        self.sent: list[bytes] = []
        self.closed = False
        self.eof_received = False

    def add(self, at: float, data: bytes) -> None:
        self.queue.append((at, data))
        self.queue.sort(key=lambda item: item[0])  # stable: same time keeps order

    def recv_ready(self) -> bool:
        return bool(self.queue) and self.queue[0][0] <= self.clock.t

    def recv(self, _nbytes: int) -> bytes:
        if not self.recv_ready():
            return b""
        return self.queue.pop(0)[1]

    def send(self, data: bytes) -> int:
        payload = bytes(data)
        self.sent.append(payload)
        for at, chunk in self.replies.pop(payload, []):
            self.add(max(at, self.clock.t), chunk)
        return len(payload)

    def exit_status_ready(self) -> bool:
        return False


class TestLan172SessionState(unittest.TestCase):
    """LAN-172: a closed channel is reported at once; a timed-out command resyncs first."""

    def test_closed_channel_is_reported_without_waiting_for_the_idle_timeout(self) -> None:
        clock = _Clock()
        channel = _TimedChannel(clock)
        channel.add(0.0, b"partial body\n")
        client = _client(channel)  # type: ignore[arg-type]

        def sleep(dt: float) -> None:
            clock.sleep(dt)
            if clock.t >= 0.3:  # the peer closes the channel at t=0.3
                channel.closed = channel.eof_received = True

        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", sleep),
        ):
            with self.assertRaises(SSHError) as ctx:
                client._read_until_prompt(timeout=30.0)
        self.assertIn("closed unexpectedly", str(ctx.exception))
        self.assertLess(clock.t, 1.0)
        self.assertEqual(ctx.exception.partial, "partial body\n")

    def test_late_output_of_a_timed_out_command_is_not_read_as_the_next(self) -> None:
        clock = _Clock()
        channel = _TimedChannel(clock)
        channel.replies[b"cmd1\n"] = [(0.0, b"cmd1\npartial line\n")]
        channel.add(1.5, b"late tail\n" + _PROMPT.encode())
        channel.replies[b"cmd2\n"] = [(1.6, b"cmd2\nresult two\n" + _PROMPT.encode())]
        client = _client(channel)  # type: ignore[arg-type]
        with (
            patch("aion.ssh.client.time.time", clock.time),
            patch("aion.ssh.client.time.sleep", clock.sleep),
        ):
            with self.assertRaises(SSHError):
                client.run("cmd1", timeout=1.0)
            out = client.run("cmd2", timeout=1.0)
        self.assertIn("result two", out)
        self.assertNotIn("late tail", out)


if __name__ == "__main__":
    unittest.main()
