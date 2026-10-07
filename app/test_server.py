"""Tests for sign-in, usage limits and security headers (no API calls, no cost).

Run from the project folder:  .venv/bin/python -m unittest app.test_server -v
"""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402

CODE = "test-code-123"


def fake_check(message, backend=None, **_):
    return {"verdict": "Suspicious", "confidence": "medium", "reasons": ["a", "b", "c"], "next_steps": ["x"],
            "model": "fake-model", "models_used": ["fake-model"], "backend": "fake", "endpoint": None,
            "request_id": None, "error": None}


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._real_check = server.run_checks.check_message
        server.run_checks.check_message = fake_check
        cls.tmp = tempfile.TemporaryDirectory()
        cls.configure()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        server.run_checks.check_message = cls._real_check
        cls.tmp.cleanup()

    @classmethod
    def configure(cls, **overrides):
        env = {"SCAMCHECK_ACCESS_CODE": CODE, "SCAMCHECK_SESSION_SECRET": "s" * 64,
               "SCAMCHECK_DEVICE_DAILY_LIMIT": "2", "SCAMCHECK_DAILY_LIMIT": "3",
               "SCAMCHECK_CHECK_COOLDOWN": "0", "SCAMCHECK_LOG_DIR": cls.tmp.name}
        env.update(overrides)
        return server.configure(env)

    def setUp(self):
        # Fresh limits and an empty log for each test, unless the test reconfigures.
        for f in Path(self.tmp.name).glob("*.jsonl"):
            f.unlink()
        self.configure()

    def request(self, method, path, body=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
        res = conn.getresponse()
        data = res.read()
        conn.close()
        try:
            payload = json.loads(data)
        except ValueError:
            payload = data.decode("utf-8", "replace")
        return res, payload

    def sign_in(self):
        res, body = self.request("POST", "/api/login", {"code": CODE})
        self.assertEqual(res.status, 200, body)
        return res.getheader("Set-Cookie").split(";", 1)[0]

    # --- sign-in ---
    def test_pages_redirect_to_sign_in(self):
        res, _ = self.request("GET", "/results")
        self.assertEqual(res.status, 303)
        self.assertEqual(res.getheader("Location"), "/login?next=/results")

    def test_api_needs_sign_in(self):
        for path in ("/api/results", "/api/governance"):
            res, body = self.request("GET", path)
            self.assertEqual(res.status, 401)
            self.assertTrue(body["login"])
        res, _ = self.request("POST", "/api/check", {"message": "hi"})
        self.assertEqual(res.status, 401)
        self.assertFalse((Path(self.tmp.name) / "checks.jsonl").exists())

    def test_public_files_need_no_sign_in(self):
        for path in ("/login", "/style.css", "/common.js", "/sw.js", "/manifest.webmanifest", "/offline.html", "/icons/icon-192.png"):
            res, _ = self.request("GET", path)
            self.assertEqual(res.status, 200, path)
        res, me = self.request("GET", "/api/me")
        self.assertEqual((me["access_required"], me["signed_in"]), (True, False))

    def test_wrong_code_rejected(self):
        res, body = self.request("POST", "/api/login", {"code": "wrong-code"})
        self.assertEqual(res.status, 401)
        self.assertIsNone(res.getheader("Set-Cookie"))

    def test_too_many_wrong_codes_blocks_even_the_right_one(self):
        for _ in range(server.LOGIN_MAX_FAILURES):
            self.request("POST", "/api/login", {"code": "wrong-code"})
        res, body = self.request("POST", "/api/login", {"code": CODE})
        self.assertEqual(res.status, 429)

    def test_spoofed_forwarded_address_cannot_dodge_the_lockout(self):
        self.configure(SCAMCHECK_TRUST_PROXY="1")
        for i in range(server.LOGIN_MAX_FAILURES):
            conn = __import__("http.client").client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            # The attacker invents a new first address each time; the front end's address (last) stays the same.
            conn.request("POST", "/api/login", json.dumps({"code": "wrong"}),
                         {"Content-Type": "application/json", "X-Forwarded-For": "10.0.0.%d, 203.0.113.9" % i})
            conn.getresponse().read()
            conn.close()
        conn = __import__("http.client").client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/login", json.dumps({"code": CODE}),
                     {"Content-Type": "application/json", "X-Forwarded-For": "10.9.9.9, 203.0.113.9"})
        self.assertEqual(conn.getresponse().status, 429)
        conn.close()

    def test_client_ip_header_setting(self):
        self.configure(SCAMCHECK_CLIENT_IP_HEADER="CF-Connecting-IP")
        import http.client as hc
        for i in range(server.LOGIN_MAX_FAILURES):
            conn = hc.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/login", json.dumps({"code": "wrong"}),
                         {"Content-Type": "application/json", "CF-Connecting-IP": "198.51.100.7"})
            conn.getresponse().read()
            conn.close()
        conn = hc.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/login", json.dumps({"code": CODE}),
                     {"Content-Type": "application/json", "CF-Connecting-IP": "198.51.100.7"})
        self.assertEqual(conn.getresponse().status, 429)  # same client: locked out
        conn.close()
        conn = hc.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/login", json.dumps({"code": CODE}),
                     {"Content-Type": "application/json", "CF-Connecting-IP": "198.51.100.8"})
        self.assertEqual(conn.getresponse().status, 200)  # a different client is unaffected
        conn.close()

    def test_client_ip_header_missing_never_falls_back_to_forwarded_for(self):
        self.configure(SCAMCHECK_CLIENT_IP_HEADER="CF-Connecting-IP", SCAMCHECK_TRUST_PROXY="1")
        import http.client as hc
        for i in range(server.LOGIN_MAX_FAILURES + 1):
            conn = hc.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/login", json.dumps({"code": "wrong"}),
                         {"Content-Type": "application/json", "X-Forwarded-For": "10.0.0.%d" % i})
            status = conn.getresponse().status
            conn.close()
        self.assertEqual(status, 429)  # faked forwarded addresses did not dodge the lockout

    def test_right_code_sets_safe_cookie(self):
        res, body = self.request("POST", "/api/login", {"code": CODE, "next": "/governance"})
        self.assertEqual(body["next"], "/governance")
        cookie = res.getheader("Set-Cookie")
        for flag in ("HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=604800"):
            self.assertIn(flag, cookie)
        self.assertNotIn("Secure", cookie)  # plain http on this computer; hosted mode adds Secure

    def test_signed_in_can_use_pages_and_api(self):
        cookie = self.sign_in()
        res, _ = self.request("GET", "/results", cookie=cookie)
        self.assertEqual(res.status, 200)
        res, me = self.request("GET", "/api/me", cookie=cookie)
        self.assertEqual((me["signed_in"], me["remaining"]), (True, 2))

    def test_tampered_cookie_rejected(self):
        cookie = self.sign_in()
        res, _ = self.request("GET", "/api/governance", cookie=cookie[:-2] + "xx")
        self.assertEqual(res.status, 401)

    def test_next_cannot_leave_the_site(self):
        for target in ("//evil.example", "https://evil.example", "/api/results"):
            _, body = self.request("POST", "/api/login", {"code": CODE, "next": target})
            self.assertEqual(body["next"], "/")

    def test_sign_out_clears_cookie(self):
        res, _ = self.request("POST", "/api/logout", {})
        self.assertIn("Max-Age=0", res.getheader("Set-Cookie"))

    # --- usage limits ---
    def test_device_limit(self):
        cookie = self.sign_in()
        for left in (1, 0):
            res, body = self.request("POST", "/api/check", {"message": "test"}, cookie)
            self.assertEqual((res.status, body["remaining"]), (200, left))
        res, body = self.request("POST", "/api/check", {"message": "test"}, cookie)
        self.assertEqual((res.status, body["limit"]), (429, "device"))
        log = (Path(self.tmp.name) / "checks.jsonl").read_text().splitlines()
        self.assertEqual(len(log), 2)  # the refused check never reached the checker
        self.assertNotIn("test", json.loads(log[0]).get("message_text", ""))  # text not stored
        self.assertIn("device", json.loads(log[0]))

    def test_app_limit(self):
        a, b = self.sign_in(), self.sign_in()
        self.request("POST", "/api/check", {"message": "1"}, a)
        self.request("POST", "/api/check", {"message": "2"}, a)
        self.request("POST", "/api/check", {"message": "3"}, b)
        res, body = self.request("POST", "/api/check", {"message": "4"}, b)
        self.assertEqual((res.status, body["limit"]), (429, "app"))

    def test_limits_survive_a_restart(self):
        cookie = self.sign_in()
        self.request("POST", "/api/check", {"message": "1"}, cookie)
        self.request("POST", "/api/check", {"message": "2"}, cookie)
        self.configure()  # simulate a restart: counts are rebuilt from the log
        res, body = self.request("POST", "/api/check", {"message": "3"}, cookie)
        self.assertEqual((res.status, body["limit"]), (429, "device"))

    def test_cooldown_between_checks(self):
        self.configure(SCAMCHECK_CHECK_COOLDOWN="60")
        cookie = self.sign_in()
        self.request("POST", "/api/check", {"message": "1"}, cookie)
        res, body = self.request("POST", "/api/check", {"message": "2"}, cookie)
        self.assertEqual((res.status, body["limit"]), (429, "cooldown"))

    # --- headers and settings ---
    def test_security_headers(self):
        res, _ = self.request("GET", "/login")
        for name in ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):
            self.assertIsNotNone(res.getheader(name), name)
        self.assertIn("frame-ancestors 'none'", res.getheader("Content-Security-Policy"))

    def test_hosted_without_code_refuses_to_start(self):
        with self.assertRaises(server.ConfigError):
            server.configure({"SCAMCHECK_HOST": "0.0.0.0", "SCAMCHECK_LOG_DIR": self.tmp.name})
        with self.assertRaises(server.ConfigError):
            server.configure({"SCAMCHECK_ACCESS_CODE": "short", "SCAMCHECK_LOG_DIR": self.tmp.name})

    def test_hosted_mode_uses_secure_cookie(self):
        cfg = self.configure(SCAMCHECK_HOST="0.0.0.0")
        self.assertTrue(cfg["secure_cookie"])


if __name__ == "__main__":
    unittest.main()
