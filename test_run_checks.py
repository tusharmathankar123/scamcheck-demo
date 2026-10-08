"""Offline tests for the API backend of run_checks.py (no key, no network).

Run from the project folder:  .venv/bin/python -m unittest test_run_checks -v
"""
import json
import unittest
from types import SimpleNamespace

import anthropic
import httpx2

import run_checks

GOOD = {"verdict": "Suspicious", "confidence": "medium", "reasons": ["a", "b", "c"], "next_steps": ["x"]}


def response(text=json.dumps(GOOD), stop_reason="end_turn", category=None):
    return SimpleNamespace(
        usage=SimpleNamespace(input_tokens=800, output_tokens=1200, cache_creation_input_tokens=None,
                              cache_read_input_tokens=None),
        model="claude-sonnet-5-5",
        _request_id="req_test",
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category=category) if stop_reason == "refusal" else None,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
    )


class FakeClient:
    def __init__(self, result):
        self.result = result
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class ApiBackendTest(unittest.TestCase):
    def check(self, result):
        client = FakeClient(result)
        return run_checks.check_message("Test message", backend="api", client=client), client

    def test_good_reply(self):
        out, client = self.check(response())
        self.assertEqual(out["verdict"], "Suspicious")
        self.assertEqual((out["model"], out["backend"], out["request_id"], out["error"]),
                         ("claude-sonnet-5-5", "api", "req_test", None))

    def test_usage_and_cost_are_recorded(self):
        out, _ = self.check(response())
        # 800 input at $2/M + 1200 output at $10/M
        self.assertEqual(out["usage"], {"input_tokens": 800, "output_tokens": 1200, "cache_creation_input_tokens": 0,
                                        "cache_read_input_tokens": 0, "cost_usd": 0.0136})

    def test_usage_recorded_when_reply_is_rejected(self):
        out, _ = self.check(response(text="not json"))
        self.assertEqual(out["verdict"], "ERROR")
        self.assertEqual(out["usage"]["output_tokens"], 1200)

    def test_network_error_has_no_usage(self):
        out, _ = self.check(anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.test")))
        self.assertIsNone(out["usage"])

    def test_request_uses_agent_instructions_no_tools_and_schema(self):
        _, client = self.check(response())
        call = client.calls[0]
        self.assertEqual(call["model"], "claude-sonnet-5-5")
        self.assertEqual(call["system"], run_checks.agent_instructions())
        self.assertNotIn("tools", call)
        self.assertEqual(call["messages"], [{"role": "user", "content": "<message>\nTest message\n</message>"}])
        self.assertEqual(call["output_config"]["format"]["schema"], run_checks.VERDICT_SCHEMA)
        self.assertNotIn("name: scamcheck", call["system"])  # front matter stripped

    def test_wrong_number_of_reasons_is_error(self):
        out, _ = self.check(response(json.dumps({**GOOD, "reasons": ["a", "b"]})))
        self.assertEqual(out["verdict"], "ERROR")
        self.assertIn("exactly 3", out["error"])

    def test_refusal_is_error(self):
        out, _ = self.check(response(text="", stop_reason="refusal", category="cyber"))
        self.assertEqual(out["verdict"], "ERROR")
        self.assertEqual(out["error"], "model declined (category: cyber)")

    def test_truncated_reply_is_error(self):
        out, _ = self.check(response(text='{"verdict": "Sus', stop_reason="max_tokens"))
        self.assertEqual(out["verdict"], "ERROR")
        self.assertIn("max_tokens", out["error"])

    def test_network_error_is_error(self):
        err = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
        out, _ = self.check(err)
        self.assertEqual(out["verdict"], "ERROR")
        self.assertIn("could not reach", out["error"])

    def test_instructions_match_agent_file_body(self):
        body = run_checks.agent_instructions()
        self.assertTrue(body.startswith("You assess one message for scam risk."))
        self.assertIn("Never claim certainty.", body)


if __name__ == "__main__":
    unittest.main()
