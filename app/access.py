"""Access control and usage limits for the ScamCheck server.

- Sessions: a shared access code exchanges for a signed cookie (HMAC-SHA256),
  holding a random device id and the time it was issued. No personal data.
- LoginLimiter: blocks an address after too many wrong codes.
- UsageCounter: per-device and app-wide daily caps on checks, plus a short
  cooldown, counted per UTC day and rebuilt from the checks log on restart.
"""
import base64
import hashlib
import hmac
import json
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def codes_match(given, expected):
    """Constant-time comparison of the submitted access code."""
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


class Sessions:
    def __init__(self, secret, max_age_seconds):
        self.secret = secret.encode("utf-8")
        self.max_age = max_age_seconds

    def _sign(self, payload):
        return _b64(hmac.new(self.secret, payload.encode("ascii"), hashlib.sha256).digest())

    def issue(self, now=None):
        payload = _b64(json.dumps({"sid": uuid.uuid4().hex, "iat": int(now or time.time())}).encode("utf-8"))
        return payload + "." + self._sign(payload)

    def verify(self, token, now=None):
        """Return the device id for a valid, unexpired token, else None."""
        try:
            payload, signature = token.split(".", 1)
            if not hmac.compare_digest(signature, self._sign(payload)):
                return None
            data = json.loads(_unb64(payload))
        except (ValueError, TypeError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("sid"), str) or not isinstance(data.get("iat"), int):
            return None
        age = (now or time.time()) - data["iat"]
        return data["sid"] if 0 <= age <= self.max_age else None


class LoginLimiter:
    def __init__(self, max_failures, window_seconds):
        self.max_failures = max_failures
        self.window = window_seconds
        self.failures = defaultdict(deque)
        self.lock = threading.Lock()

    def _prune(self, address, now):
        q = self.failures[address]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def blocked(self, address, now=None):
        with self.lock:
            return len(self._prune(address, now or time.time())) >= self.max_failures

    def record_failure(self, address, now=None):
        with self.lock:
            self._prune(address, now or time.time()).append(now or time.time())

    def reset(self, address):
        with self.lock:
            self.failures.pop(address, None)


def utc_day(ts=None):
    return datetime.fromtimestamp(ts if ts is not None else time.time(), timezone.utc).strftime("%Y-%m-%d")


class UsageCounter:
    def __init__(self, device_limit, app_limit, cooldown_seconds):
        self.device_limit = device_limit
        self.app_limit = app_limit
        self.cooldown = cooldown_seconds
        self.day = utc_day()
        self.app_count = 0
        self.device_counts = defaultdict(int)
        self.last_check = {}
        self.lock = threading.Lock()

    def _roll(self, now):
        today = utc_day(now)
        if today != self.day:
            self.day, self.app_count = today, 0
            self.device_counts.clear()

    def rebuild(self, records, now=None):
        """Count today's checks from the checks log, so a restart doesn't reset the limits."""
        with self.lock:
            self._roll(now or time.time())
            for r in records:
                if str(r.get("timestamp", "")).startswith(self.day):
                    self.app_count += 1
                    if r.get("device"):
                        self.device_counts[r["device"]] += 1

    def reserve(self, device, now=None):
        """Claim one check for this device. Returns (ok, reason, remaining_for_device)."""
        now = now or time.time()
        with self.lock:
            self._roll(now)
            used = self.device_counts[device]
            if used >= self.device_limit:
                return False, "device", 0
            if self.app_count >= self.app_limit:
                return False, "app", self.device_limit - used
            last = self.last_check.get(device)
            if last is not None and now - last < self.cooldown:
                return False, "cooldown", self.device_limit - used
            self.device_counts[device] = used + 1
            self.app_count += 1
            self.last_check[device] = now
            return True, None, self.device_limit - used - 1

    def remaining(self, device, now=None):
        with self.lock:
            self._roll(now or time.time())
            return max(0, min(self.device_limit - self.device_counts[device], self.app_limit - self.app_count))
