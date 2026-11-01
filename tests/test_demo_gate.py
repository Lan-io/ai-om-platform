"""LAN-156 cloud demo access gate: temp-dir config/state, loopback HTTP only."""

from __future__ import annotations

import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.demo.gate import (  # noqa: E402
    COOKIE_NAME,
    Gate,
    GateConfig,
    GateError,
    GateState,
    Policy,
    hash_code,
    issue_session,
    main,
    read_cookie,
    serve,
    session_valid,
    verify_code,
)

CODE = "Demo-7Q4K-M2"


class Clock:
    def __init__(self, now: float = 1_800_000_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class GateCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.config = base / "etc" / "gate.json"
        self.state = base / "var" / "state.json"
        GateConfig(code_hash=hash_code(CODE, iterations=1000), secret=b"k" * 32).save(self.config)
        self.clock = Clock()
        self.lines: list[str] = []
        self.gate = Gate(self.config, self.state, Policy(), clock=self.clock, log=self.lines.append)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class TestSecrets(unittest.TestCase):
    def test_hash_round_trip_and_no_plaintext(self) -> None:
        stored = hash_code(CODE, iterations=1000)
        self.assertNotIn(CODE, stored)
        self.assertTrue(verify_code(CODE, stored))
        self.assertFalse(verify_code(CODE + "x", stored))
        self.assertFalse(verify_code(CODE, "garbage"))
        self.assertFalse(verify_code(CODE, "md5$1$00$00"))

    def test_session_signature_and_expiry(self) -> None:
        token = issue_session(b"s" * 32, 1000.0, 60)
        self.assertTrue(session_valid(token, b"s" * 32, 1000.0))
        self.assertFalse(session_valid(token, b"s" * 32, 1061.0))
        self.assertFalse(session_valid(token, b"t" * 32, 1000.0))
        exp, nonce, sig = token.split(".")
        self.assertFalse(session_valid(f"{int(exp) + 9999}.{nonce}.{sig}", b"s" * 32, 1000.0))
        self.assertFalse(session_valid("x.y", b"s" * 32, 1000.0))

    def test_read_cookie(self) -> None:
        self.assertEqual(read_cookie(f"a=1; {COOKIE_NAME}=tok; b=2"), "tok")
        self.assertIsNone(read_cookie("a=1"))
        self.assertIsNone(read_cookie(None))


class TestPolicy(GateCase):
    def test_right_code_issues_session(self) -> None:
        result = self.gate.login("203.0.113.7", CODE)
        self.assertEqual(result.status, "ok")
        self.assertTrue(self.gate.authorized(f"{COOKIE_NAME}={result.token}"))
        self.assertFalse(self.gate.authorized(None))
        self.assertIn("gate OK ip=203.0.113.7", self.lines)

    def test_second_wrong_code_locks_address_even_for_right_code(self) -> None:
        first = self.gate.login("203.0.113.7", "nope-1")
        self.assertEqual((first.status, first.remaining), ("wrong", 1))
        second = self.gate.login("203.0.113.7", "nope-2")
        self.assertEqual(second.status, "locked")
        self.assertEqual(self.gate.login("203.0.113.7", CODE).status, "locked")
        self.assertTrue(self.gate.is_locked("203.0.113.7"))
        self.assertIn("gate LOCK ip=203.0.113.7", self.lines)
        # Another address is unaffected.
        self.assertEqual(self.gate.login("198.51.100.9", CODE).status, "ok")

    def test_lock_survives_restart_and_time(self) -> None:
        self.gate.login("203.0.113.7", "a")
        self.gate.login("203.0.113.7", "b")
        self.clock.now += 30 * 24 * 3600
        fresh = Gate(self.config, self.state, Policy(), clock=self.clock, log=self.lines.append)
        self.assertEqual(fresh.login("203.0.113.7", CODE).status, "locked")

    def test_failures_expire_outside_window(self) -> None:
        self.gate.login("203.0.113.7", "a")
        self.clock.now += 24 * 3600 + 1
        self.assertEqual(self.gate.login("203.0.113.7", "b").status, "wrong")

    def test_success_clears_the_failure_count(self) -> None:
        self.gate.login("203.0.113.7", "a")
        self.assertEqual(self.gate.login("203.0.113.7", CODE).status, "ok")
        self.assertEqual(self.gate.login("203.0.113.7", "b").status, "wrong")

    def test_global_breaker_pauses_new_logins_but_keeps_sessions(self) -> None:
        open_session = self.gate.login("198.51.100.1", CODE).token
        for i in range(10):
            self.gate.login(f"203.0.113.{i + 10}", "x")
        self.assertEqual(self.gate.login("198.51.100.2", CODE).status, "paused")
        self.assertTrue(self.gate.authorized(f"{COOKIE_NAME}={open_session}"))
        self.clock.now += 3601
        self.assertEqual(self.gate.login("198.51.100.2", CODE).status, "ok")

    def test_unreadable_state_fails_closed(self) -> None:
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text("{broken", encoding="utf-8")
        with self.assertRaises(GateError):
            self.gate.login("203.0.113.7", CODE)

    def test_cli_unlock_and_status(self) -> None:
        self.gate.login("203.0.113.7", "a")
        self.gate.login("203.0.113.7", "b")
        args = ["--config", str(self.config), "--state", str(self.state)]
        with patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(main(args + ["status"]), 0)
        self.assertIn("203.0.113.7", json.loads(out.getvalue())["locks"])
        with patch("sys.stdout", io.StringIO()):
            self.assertEqual(main(args + ["unlock", "--ip", "203.0.113.7"]), 0)
        self.assertEqual(self.gate.login("203.0.113.7", CODE).status, "ok")
        self.assertEqual(GateState.load(self.state).locks, {})
        self.assertEqual(main(args + ["unlock", "--ip", "not-an-ip"]), 2)

    def test_cli_set_code_and_revoke_sign_everyone_out(self) -> None:
        token = self.gate.login("203.0.113.7", CODE).token
        args = ["--config", str(self.config), "--state", str(self.state)]
        with patch("sys.stdin", io.StringIO("New-Code-9X\n")), patch("sys.stdout", io.StringIO()):
            self.assertEqual(main(args + ["set-code", "--stdin"]), 0)
        self.assertNotIn("New-Code-9X", self.config.read_text(encoding="utf-8"))
        self.assertFalse(self.gate.authorized(f"{COOKIE_NAME}={token}"))
        self.assertEqual(self.gate.login("198.51.100.3", "New-Code-9X").status, "ok")
        with patch("sys.stdin", io.StringIO("short\n")), patch("sys.stderr", io.StringIO()):
            self.assertEqual(main(args + ["set-code", "--stdin"]), 2)

    def test_serve_refuses_missing_config(self) -> None:
        with patch("sys.stderr", io.StringIO()):
            code = main(["--config", str(self.config.parent / "missing.json"), "--state", str(self.state), "serve"])
        self.assertEqual(code, 2)


class TestHttp(GateCase):
    def setUp(self) -> None:
        super().setUp()
        self.httpd = serve(self.gate, 0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def _req(
        self, method: str, path: str, body: str | None = None, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], str]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = {"X-Real-IP": "203.0.113.7", **(headers or {})}
        if body is not None:
            hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        result = (resp.status, {k.lower(): v for k, v in resp.getheaders()}, text)
        conn.close()
        return result

    def test_binds_loopback_only(self) -> None:
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")

    def test_auth_endpoint_and_login_flow(self) -> None:
        self.assertEqual(self._req("GET", "/_gate/auth")[0], 401)
        status, _, page = self._req("GET", "/_gate/")
        self.assertEqual(status, 200)
        self.assertIn('name="code"', page)
        self.assertNotIn("<script", page)
        status, headers, _ = self._req("POST", "/_gate/login", urlencode({"code": CODE}))
        self.assertEqual(status, 303)
        cookie = headers["set-cookie"]
        for flag in ("HttpOnly", "SameSite=Strict", "Secure", "Path=/"):
            self.assertIn(flag, cookie)
        token = cookie.split(";")[0]
        self.assertEqual(self._req("GET", "/_gate/auth", headers={"Cookie": token})[0], 204)
        self.assertEqual(self._req("GET", "/_gate/", headers={"Cookie": token})[0], 303)

    def test_two_wrong_codes_lock_over_http(self) -> None:
        status, _, page = self._req("POST", "/_gate/login", urlencode({"code": "wrong-1"}))
        self.assertEqual(status, 401)
        self.assertIn("还可再试 1 次", page)
        status, _, page = self._req("POST", "/_gate/login", urlencode({"code": "wrong-2"}))
        self.assertEqual(status, 403)
        self.assertNotIn('name="code"', page)
        self.assertEqual(self._req("POST", "/_gate/login", urlencode({"code": CODE}))[0], 403)
        self.assertEqual(self._req("GET", "/_gate/")[0], 403)
        other = {"X-Real-IP": "198.51.100.9"}
        self.assertEqual(self._req("GET", "/_gate/", headers=other)[0], 200)

    def test_rejects_bad_bodies(self) -> None:
        self.assertEqual(self._req("POST", "/_gate/login", "x" * 4096)[0], 400)
        self.assertEqual(
            self._req("POST", "/_gate/login", '{"code": 1}', headers={"Content-Type": "application/json"})[0], 400
        )
        self.assertEqual(self._req("GET", "/api/days")[0], 404)
        self.assertEqual(GateState.load(self.state).fails, {})

    def test_logout_clears_cookie(self) -> None:
        status, headers, _ = self._req("POST", "/_gate/logout", "")
        self.assertEqual(status, 303)
        self.assertIn("Max-Age=0", headers["set-cookie"])


class TestSocketTimeout(GateCase):
    def test_handler_has_a_socket_timeout(self) -> None:
        # Single-threaded server: a stalled client must not block every login.
        httpd = serve(self.gate, 0, secure_cookie=False)
        try:
            timeout = getattr(httpd.RequestHandlerClass, "timeout", None)
            self.assertIsNotNone(timeout)
            assert timeout is not None
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, 30)
        finally:
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
