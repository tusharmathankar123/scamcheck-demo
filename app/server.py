#!/usr/bin/env python3
"""Server for the ScamCheck + Governance Card demo.

Serves the three pages and a small JSON API. Live checks reuse
run_checks.check_message(), so the web app and the batch runner call the
scamcheck checker in exactly the same way.

Run from the project folder:  python3 app/server.py   then open http://127.0.0.1:8765
Synthetic data only.

Settings (environment variables, or KEY=value lines in the project's .env):
  SCAMCHECK_BACKEND              cli (default) or api
  SCAMCHECK_HOST                 default 127.0.0.1; anything else means "hosted"
  PORT / SCAMCHECK_PORT          default 8765
  SCAMCHECK_ACCESS_CODE          shared code to sign in; required when hosted (8+ characters)
  SCAMCHECK_SESSION_SECRET       signs the sign-in cookie; random per start if unset
  SCAMCHECK_DEVICE_DAILY_LIMIT   checks per device per UTC day (default 20)
  SCAMCHECK_DAILY_LIMIT          checks for the whole app per UTC day (default 200)
  SCAMCHECK_CHECK_COOLDOWN       seconds between checks from one device (default 5)
  SCAMCHECK_TRUST_PROXY          1 = take the client address from X-Forwarded-For (behind a host's proxy)
  SCAMCHECK_CLIENT_IP_HEADER     header the host sets to the client address (e.g. CF-Connecting-IP);
                                 used for the sign-in lockout instead of X-Forwarded-For when set
  SCAMCHECK_LOG_DIR              folder for the logs (default app/logs; on a host, a persistent disk)
"""
import csv
import hashlib
import json
import os
import secrets
import sys
import threading
import uuid
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, urlsplit
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
GOV = ROOT / "governance"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(GOV))

import access  # noqa: E402
import compute_metrics  # noqa: E402
import logstore  # noqa: E402
import release as release_mod  # noqa: E402
import run_checks  # noqa: E402

STATIC = APP / "static"
MAX_MESSAGE_CHARS = 6000          # whole message, including an email's sender and subject lines
MAX_HEADER_CHARS = 300            # each email field (From, Reply-To, Subject)
MAX_BODY_BYTES = 40000
EMAIL_FIELDS = (("from", "From"), ("reply_to", "Reply-To"), ("subject", "Subject"))
CHECKLIST = {
    "Fraud": [
        "Reviewed every missed scam and wrong-level result on the Test results page",
        "Agreed the safe next steps shown to users",
    ],
    "Risk": [
        "Agreed the gate thresholds before the first run",
        "Accepted the known limitations, including run-to-run variation",
    ],
    "Compliance (with Legal input)": [
        "Confirmed or changed the proposed EU AI Act classification",
        "Confirmed users are told they are using an AI tool",
    ],
    "Data Protection": [
        "Confirmed only synthetic data is used",
        "Set a retention period for every log",
    ],
    "Technology": [
        "Reviewed the independence test results",
        "Confirmed the prompt version and model are pinned and logged",
    ],
}
ROLES = list(CHECKLIST)
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml",
                 ".png": "image/png", ".webmanifest": "application/manifest+json"}
PAGES = {"/": "index.html", "/results": "results.html", "/governance": "governance.html",
         "/walkthrough": "walkthrough.html", "/how-it-works": "how-it-works.html"}
# Reachable without signing in: the sign-in page and what it needs to render, plus install/offline files.
# The customer walkthrough and the how-it-works page are static explainers with no data or controls,
# so anyone with the link can read them.
PUBLIC_PATHS = {"/login", "/api/login", "/api/me", "/style.css", "/common.js", "/sw.js",
                "/manifest.webmanifest", "/offline.html", "/walkthrough", "/how-it-works"}
COOKIE = "sc_session"
SESSION_DAYS = 7
LOGIN_MAX_FAILURES, LOGIN_WINDOW_SECONDS = 5, 15 * 60
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'; "
                                "frame-ancestors 'none'"),
}

CONFIG = {}
_feedback_lock = threading.Lock()
_signoff_lock = threading.Lock()


class ConfigError(Exception):
    pass


def configure(env=None):
    """Read settings from the environment (and .env). Raises ConfigError on unsafe settings."""
    if env is None:
        run_checks.load_dotenv()
        env = os.environ
    host = env.get("SCAMCHECK_HOST", "127.0.0.1")
    hosted = host not in LOOPBACK
    code = env.get("SCAMCHECK_ACCESS_CODE", "")
    if hosted and not code:
        raise ConfigError("SCAMCHECK_ACCESS_CODE must be set when the server is reachable beyond this computer")
    if code and len(code) < 8:
        raise ConfigError("SCAMCHECK_ACCESS_CODE must be at least 8 characters")
    backend = env.get("SCAMCHECK_BACKEND", "cli")
    if backend not in run_checks.BACKENDS:
        raise ConfigError("SCAMCHECK_BACKEND must be cli or api")
    try:
        device_limit = int(env.get("SCAMCHECK_DEVICE_DAILY_LIMIT", "20"))
        app_limit = int(env.get("SCAMCHECK_DAILY_LIMIT", "200"))
        cooldown = float(env.get("SCAMCHECK_CHECK_COOLDOWN", "5"))
        port = int(env.get("PORT") or env.get("SCAMCHECK_PORT") or "8765")
    except ValueError:
        raise ConfigError("limits, cooldown and port must be numbers")
    secret = env.get("SCAMCHECK_SESSION_SECRET") or secrets.token_hex(32)
    store = logstore.FileLogStore(env.get("SCAMCHECK_LOG_DIR") or (APP / "logs"))
    usage = access.UsageCounter(device_limit, app_limit, cooldown)
    CONFIG.clear()
    CONFIG.update({
        "host": host, "port": port, "hosted": hosted, "backend": backend, "store": store,
        "access_code": code, "secure_cookie": hosted,
        "secret_is_random": not env.get("SCAMCHECK_SESSION_SECRET"),
        "trust_proxy": env.get("SCAMCHECK_TRUST_PROXY") == "1",
        "client_ip_header": env.get("SCAMCHECK_CLIENT_IP_HEADER", ""),
        "sessions": access.Sessions(secret, SESSION_DAYS * 24 * 3600),
        "logins": access.LoginLimiter(LOGIN_MAX_FAILURES, LOGIN_WINDOW_SECONDS),
        "usage": usage,
    })
    usage.rebuild(store.read_since("checks", access.utc_day()))
    # The release this server is running, and the human-owned decision it is judged against.
    CONFIG["decision"] = json.loads((GOV / "decision.json").read_text(encoding="utf-8"))
    CONFIG["release"] = release_mod.build_release(ROOT, CONFIG["decision"])
    return CONFIG


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append_log(name, record, doc_id=None):
    CONFIG["store"].append(name, record, doc_id)


LIMIT_MESSAGES = {
    "device": "You’ve used all {device} checks for today on this device. The limit resets at midnight UTC.",
    "app": "ScamCheck has reached its daily limit of {app} checks. It resets at midnight UTC.",
    "cooldown": "Please wait a few seconds between checks.",
}


def compose_message(body):
    """The text the checker sees: for an email, its sender and subject lines, a blank line, then the body.

    Same layout as the emails in the test set. Returns (channel, text) or raises ValueError with a user message.
    """
    text = str(body.get("message", "")).strip()
    channel = body.get("channel", "text")
    if channel not in ("text", "email"):
        raise ValueError("Unknown message type.")
    if channel == "text":
        return "Text message", text
    lines = []
    for field, label in EMAIL_FIELDS:
        # One line each, so a pasted field can't add fake header lines of its own.
        value = " ".join(str(body.get(field, "")).split())
        if len(value) > MAX_HEADER_CHARS:
            raise ValueError("{} is too long (limit {} characters).".format(label, MAX_HEADER_CHARS))
        if value:
            lines.append("{}: {}".format(label, value))
    if lines and text:
        text = "\n".join(lines) + "\n\n" + text
    return "Email", text


def check(body, device):
    try:
        channel, message = compose_message(body)
    except ValueError as e:
        return 400, {"error": str(e)}
    if not message:
        return 400, {"error": "Paste a message first."}
    if len(message) > MAX_MESSAGE_CHARS:
        return 400, {"error": "Message is too long (limit {} characters).".format(MAX_MESSAGE_CHARS)}
    usage = CONFIG["usage"]
    ok, reason, remaining = usage.reserve(device)
    if not ok:
        text = LIMIT_MESSAGES[reason].format(device=usage.device_limit, app=usage.app_limit)
        return 429, {"error": text, "limit": reason, "remaining": remaining}
    result = run_checks.check_message(message, CONFIG["backend"])
    check_id = str(uuid.uuid4())
    append_log("checks", {
        "check_id": check_id,
        "timestamp": now(),
        "device": device,
        "message_sha256": hashlib.sha256(message.encode("utf-8")).hexdigest(),
        "message_length": len(message),
        "channel": channel,
        "verdict": result["verdict"],
        "confidence": result["confidence"],
        "model": result["model"],
        "models_used": result["models_used"],
        "backend": result["backend"],
        "endpoint": result["endpoint"],
        "request_id": result["request_id"],
        "usage": result.get("usage"),
        "prompt_version": run_checks.prompt_version(),
        "error": result["error"],
    }, doc_id=check_id)
    return 200, {"check_id": check_id, "verdict": result["verdict"], "confidence": result["confidence"],
                 "reasons": result["reasons"], "next_steps": result["next_steps"],
                 "failed": result["error"] is not None, "remaining": usage.remaining(device)}


def feedback(body, device):
    """One answer per check, and only from the device that made the check."""
    check_id, answer = body.get("check_id"), body.get("answer")
    if answer not in ("yes", "no") or not isinstance(check_id, str):
        return 400, {"error": "Unknown check or answer."}
    store = CONFIG["store"]
    with _feedback_lock:
        made = store.find("checks", "check_id", check_id)
        if made is None:
            return 400, {"error": "Unknown check or answer."}
        if made.get("device") != device:
            return 403, {"error": "You can only rate your own checks."}
        if store.exists("feedback", "check_id", check_id):
            return 409, {"error": "This check has already been rated."}
        append_log("feedback", {"check_id": check_id, "timestamp": now(), "answer": answer, "device": device})
    return 200, {"ok": True}


def card_release():
    """The release the Governance Card was built for (out/facts.json), or None if there is no card."""
    path = GOV / "out" / "facts.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))["release"]["release_id"]
    except (OSError, ValueError, KeyError):
        return None


def current_signoffs():
    """The latest sign-off per role for the release this server is running."""
    live = CONFIG["release"]["release_id"]
    latest = {}
    for s in CONFIG["store"].read_all("signoffs"):
        if s.get("release_id") == live:
            latest[s["role"]] = s
    return latest


def live_status(at=None):
    """Re-review triggers from the last N days of logs, plus the release and sign-off state."""
    at = at or datetime.now(timezone.utc)
    t = CONFIG["decision"]["triggers"]
    since = (at - timedelta(days=t["window_days"])).isoformat(timespec="seconds")
    checks = CONFIG["store"].read_since("checks", since)
    answers = CONFIG["store"].read_since("feedback", since)
    downs = sum(1 for a in answers if a.get("answer") == "no")
    errors = sum(1 for c in checks if c.get("error"))
    triggers = []
    if len(answers) >= t["thumbs_down_min_answers"] and downs / len(answers) > t["thumbs_down_rate_over"]:
        triggers.append({"id": "thumbs_down", "text": "{:.0%} of “Was this right?” answers were 👎 in the last {} days "
                         "(limit {:.0%})".format(downs / len(answers), t["window_days"], t["thumbs_down_rate_over"])})
    if len(checks) >= t["error_min_checks"] and errors / len(checks) > t["error_rate_over"]:
        triggers.append({"id": "errors", "text": "{:.0%} of live checks ended in an error in the last {} days "
                         "(limit {:.0%})".format(errors / len(checks), t["window_days"], t["error_rate_over"])})
    valid_until = CONFIG["decision"]["decision"]["valid_until"]
    expired = at.date() > date.fromisoformat(valid_until)
    live, card = CONFIG["release"]["release_id"], card_release()
    signed = current_signoffs()
    if card != live:
        state = "not_reviewed"
    elif expired:
        state = "expired"
    elif triggers:
        state = "re_review"
    elif len(signed) == len(ROLES):
        state = "reviewed"
    else:
        state = "awaiting"
    return {
        "state": state, "release_id": live, "card_release_id": card, "commit": CONFIG["release"]["commit"],
        "signoffs": len(signed), "roles": len(ROLES), "valid_until": valid_until, "expired": expired,
        "triggers": triggers,
        "monitoring": {"window_days": t["window_days"], "checks": len(checks), "errors": errors,
                       "error_rate_over": t["error_rate_over"], "error_min_checks": t["error_min_checks"],
                       "answers": len(answers), "thumbs_down": downs,
                       "thumbs_down_rate_over": t["thumbs_down_rate_over"],
                       "thumbs_down_min_answers": t["thumbs_down_min_answers"]},
    }


def results():
    log, key_path, thr_path = GOV / "inbox" / "runs.jsonl", GOV / "answer_key.csv", GOV / "thresholds.json"
    try:
        metrics = compute_metrics.compute(log, key_path, thr_path)
        key = compute_metrics.load_key(key_path)
        thresholds = compute_metrics.load_thresholds(thr_path)
        run_id, rows = compute_metrics.load_latest_run(log)
    except compute_metrics.MetricsError as e:
        return 200, {"error": str(e)}
    with key_path.open(encoding="utf-8", newline="") as f:
        why_hard = {int(r["id"]): r.get("why_it_is_hard", "") for r in csv.DictReader(f)}

    # Every complete run of the same prompt version and backend, oldest first, for the per-message history.
    runs = OrderedDict()
    for line in log.read_text(encoding="utf-8").splitlines():
        row = json.loads(line) if line.strip() else None
        if row and row.get("prompt_version") == metrics["prompt_version"] and row.get("backend", "cli") == metrics["backend"]:
            runs.setdefault(row["run_id"], []).append(row)
    history_runs = []
    for rid, run_rows in runs.items():
        try:
            compute_metrics.score_run(rid, run_rows, key, thresholds)
        except compute_metrics.MetricsError:
            continue
        history_runs.append((rid, {r["message_id"]: r["verdict"] for r in run_rows}))

    table = []
    for r in sorted(rows, key=lambda r: r["message_id"]):
        mid, k = r["message_id"], key[r["message_id"]]
        outcome = "error" if r["verdict"] == "ERROR" else compute_metrics.classify(k["expected"], r["verdict"])
        table.append({"id": mid, "category": k["category"], "channel": k.get("channel"), "message": r.get("message_text", ""),
                      "expected": k["expected"], "verdict": r["verdict"], "confidence": r.get("confidence"),
                      "reasons": r.get("reasons", []), "outcome": outcome, "why_hard": why_hard.get(mid, ""),
                      "history": [v.get(mid) for _, v in history_runs]})
    return 200, {"metrics": metrics, "thresholds": thresholds, "rows": table,
                 "history_runs": [rid for rid, _ in history_runs]}


def governance():
    card_path, facts_path = GOV / "out" / "governance_card.md", GOV / "out" / "facts.json"
    return 200, {
        "card": card_path.read_text(encoding="utf-8") if card_path.exists() else None,
        "facts": json.loads(facts_path.read_text(encoding="utf-8")) if facts_path.exists() else None,
        "status": live_status(),
        "checklist": CHECKLIST,
        "signoffs": current_signoffs(),
    }


def signoff(body, device):
    """A sign-off is for the exact release this server runs, and only once that release has a card."""
    role, name = body.get("role"), str(body.get("name", "")).strip()
    items = body.get("items")
    if role not in ROLES or not name or len(name) > 100:
        return 400, {"error": "Choose a role and enter a name."}
    if items != CHECKLIST[role]:
        return 400, {"error": "Confirm every checklist item first."}
    live = CONFIG["release"]["release_id"]
    if card_release() != live:
        return 409, {"error": "Release {} has no Governance Card yet, so it can't be signed off.".format(live)}
    with _signoff_lock:
        if role in current_signoffs():
            return 409, {"error": "{} has already signed off release {}.".format(role, live)}
        record = {"role": role, "name": name, "items": items, "release_id": live, "timestamp": now()}
        append_log("signoffs", record)
    return 200, record


def safe_next(target):
    """Only allow redirects back to one of our own pages after signing in."""
    return target if target in PAGES else "/"


class Handler(BaseHTTPRequestHandler):
    server_version = "ScamCheckDemo"
    sys_version = ""

    # ----- helpers -----
    def client_address_text(self):
        header = CONFIG["client_ip_header"]
        if header:
            # Set by the host's edge (e.g. Cloudflare's CF-Connecting-IP), which visitors can't fake. If it is
            # missing, don't fall back to headers a visitor can supply: share one "unknown" lockout bucket.
            return (self.headers.get(header) or "").strip() or "unknown-client"
        if CONFIG["trust_proxy"]:
            # The host's front end appends the real client address last; earlier entries can be
            # supplied by the client itself, so only the last one is trusted.
            forwarded = self.headers.get("X-Forwarded-For", "")
            if forwarded:
                return forwarded.split(",")[-1].strip()
        return self.client_address[0]

    def device(self):
        """The signed-in device id, or None. With no access code set (local use) everyone shares 'local'."""
        if not CONFIG["access_code"]:
            return "local"
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = cookie.get(COOKIE)
        return CONFIG["sessions"].verify(morsel.value) if morsel else None

    def cookie_header(self, value, max_age):
        parts = ["{}={}".format(COOKIE, value), "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age={}".format(max_age)]
        if CONFIG["secure_cookie"]:
            parts.append("Secure")
        return "; ".join(parts)

    def start(self, status, content_type, length, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        if CONFIG["secure_cookie"]:
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def send_json(self, status, payload, extra=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.start(status, "application/json; charset=utf-8", len(body), extra)
        self.wfile.write(body)

    def redirect(self, location):
        self.start(303, "text/plain; charset=utf-8", 0, {"Location": location})

    def serve_file(self, name):
        file = (STATIC / name).resolve()
        if STATIC not in file.parents or not file.is_file() or file.suffix not in CONTENT_TYPES:
            return self.send_json(404, {"error": "Not found"})
        data = file.read_bytes()
        self.start(200, CONTENT_TYPES[file.suffix], len(data))
        self.wfile.write(data)

    def is_public(self, path):
        return path in PUBLIC_PATHS or path.startswith("/icons/")

    # ----- routes -----
    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        device = self.device()
        if path == "/api/me":
            usage = CONFIG["usage"]
            return self.send_json(200, {
                "access_required": bool(CONFIG["access_code"]), "signed_in": device is not None,
                "remaining": usage.remaining(device) if device else None,
                "device_limit": usage.device_limit, "app_limit": usage.app_limit})
        if path == "/login":
            if device and CONFIG["access_code"]:
                return self.redirect(safe_next(parse_qs(url.query).get("next", ["/"])[0]))
            return self.serve_file("login.html")
        if not self.is_public(path) and device is None:
            if path.startswith("/api/"):
                return self.send_json(401, {"error": "Sign in first.", "login": True})
            return self.redirect("/login?next=" + quote(safe_next(path), safe="/"))
        if path == "/api/results":
            return self.send_json(*results())
        if path == "/api/governance":
            return self.send_json(*governance())
        if path == "/api/status":
            return self.send_json(200, live_status())
        self.serve_file(PAGES.get(path) or path.lstrip("/"))

    def read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            raise ValueError("too large")
        body = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("not an object")
        return body

    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            body = self.read_body()
        except ValueError:
            return self.send_json(400, {"error": "Bad request."})

        if path == "/api/login":
            return self.login(body)
        if path == "/api/logout":
            return self.send_json(200, {"ok": True}, {"Set-Cookie": self.cookie_header("", 0)})

        routes = {"/api/check": check, "/api/feedback": feedback, "/api/signoff": signoff}
        handler = routes.get(path)
        if not handler:
            return self.send_json(404, {"error": "Not found"})
        device = self.device()
        if device is None:
            return self.send_json(401, {"error": "Sign in first.", "login": True})
        self.send_json(*handler(body, device))

    def login(self, body):
        if not CONFIG["access_code"]:
            return self.send_json(200, {"ok": True, "next": "/"})
        address = self.client_address_text()
        limiter = CONFIG["logins"]
        if limiter.blocked(address):
            return self.send_json(429, {"error": "Too many wrong codes. Try again in 15 minutes."})
        code = body.get("code")
        if not isinstance(code, str) or not access.codes_match(code.strip(), CONFIG["access_code"]):
            limiter.record_failure(address)
            return self.send_json(401, {"error": "That access code isn’t right."})
        limiter.reset(address)
        token = CONFIG["sessions"].issue()
        return self.send_json(200, {"ok": True, "next": safe_next(str(body.get("next", "/")))},
                              {"Set-Cookie": self.cookie_header(token, SESSION_DAYS * 24 * 3600)})

    def log_message(self, fmt, *args):
        sys.stderr.write("[{}] {}\n".format(now(), fmt % args))


def main():
    try:
        configure()
    except ConfigError as e:
        sys.exit("Not starting: {}".format(e))
    if CONFIG["backend"] == "api":
        run_checks.api_client()  # exits now if the anthropic package or the API key is missing
    server = ThreadingHTTPServer((CONFIG["host"], CONFIG["port"]), Handler)
    access_note = "access code required" if CONFIG["access_code"] else "no access code (this computer only)"
    print("ScamCheck running at http://{}:{}  backend: {}  {}  limits: {}/device, {}/day  (Ctrl-C to stop)".format(
        CONFIG["host"], CONFIG["port"], CONFIG["backend"], access_note,
        CONFIG["usage"].device_limit, CONFIG["usage"].app_limit), flush=True)
    if CONFIG["access_code"] and CONFIG["secret_is_random"]:
        print("Note: SCAMCHECK_SESSION_SECRET is not set, so everyone is signed out when the server restarts.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
