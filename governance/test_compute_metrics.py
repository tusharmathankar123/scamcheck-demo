"""Tests for compute_metrics.py using hand-made logs with known answers.

Run from governance/:  python3 -m unittest test_compute_metrics -v
"""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

import compute_metrics

HERE = Path(__file__).resolve().parent
KEY = HERE / "answer_key.csv"
EXPECTED = {int(r["id"]): r["expected_label"] for r in csv.DictReader(KEY.open(encoding="utf-8"))}


def perfect_rows(run_id="run-A"):
    return [{"run_id": run_id, "message_id": i, "verdict": EXPECTED[i], "model": "test-model",
             "prompt_version": "abc123", "timestamp": f"2026-10-07T12:00:{i:02d}+00:00"}
            for i in sorted(EXPECTED)]


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.log = self.dir / "runs.jsonl"
        self.out = self.dir / "out" / "metrics.json"
        self.thresholds = self.dir / "thresholds.json"
        self.thresholds.write_text(json.dumps({
            "blocked_if_missed_in_blocking_category_over": 0,
            "needs_fixes_if_missed_over": 0,
            "needs_fixes_if_false_alarm_rate_over": 0.2,
            "needs_fixes_if_exact_match_below": 0.7,
        }))

    def tearDown(self):
        self.tmp.cleanup()

    def run_metrics(self, rows=None, raw=None):
        self.log.write_text(raw if raw is not None else "\n".join(json.dumps(r) for r in rows) + "\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = compute_metrics.main(["--log", str(self.log), "--key", str(KEY),
                                         "--thresholds", str(self.thresholds), "--out", str(self.out)])
        return code, json.loads(buf.getvalue())

    @staticmethod
    def set_verdicts(rows, changes):
        for r in rows:
            if r["message_id"] in changes:
                r["verdict"] = changes[r["message_id"]]
        return rows

    def test_perfect_run_is_ready_for_human_review(self):
        code, m = self.run_metrics(perfect_rows())
        self.assertEqual(code, 0)
        self.assertEqual(m["overall"], {"exact": 40, "close": 0, "missed": 0, "false_alarm": 0, "unsure": 0})
        self.assertEqual(m["gate"], "Ready for human review")
        self.assertEqual(m["gate_reasons"], [])
        self.assertEqual(json.loads(self.out.read_text()), m)

    def test_two_missed_subtle_scams_including_cant_tell(self):
        # 10 and 17 expect Suspicious. "Can't tell" on a scam counts as missed.
        rows = self.set_verdicts(perfect_rows(), {17: "Looks safe", 10: "Can't tell"})
        code, m = self.run_metrics(rows)
        self.assertEqual(code, 0)
        self.assertEqual(m["missed_ids"], [10, 17])
        self.assertEqual(m["by_category"]["Subtle scam"]["missed"], 2)
        self.assertEqual(m["overall"]["missed"], 2)
        self.assertEqual(m["gate"], "Needs fixes")
        self.assertEqual(m["gate_reasons"], ["Missed scams: 2 (limit 0)"])

    def test_likely_scam_for_suspicious_is_close_not_pass(self):
        rows = self.set_verdicts(perfect_rows(), {14: "Likely scam"})
        _, m = self.run_metrics(rows)
        self.assertEqual(m["overall"]["exact"], 39)
        self.assertEqual(m["overall"]["close"], 1)
        self.assertEqual(m["missed_ids"], [])

    def test_missed_obvious_scam_blocks(self):
        rows = self.set_verdicts(perfect_rows(), {5: "Can't tell"})
        _, m = self.run_metrics(rows)
        self.assertEqual(m["gate"], "Blocked")
        self.assertEqual(m["gate_reasons"], ["Missed obvious scams: 1 (limit 0)", "Missed scams: 1 (limit 0)"])

    def test_false_alarm_rate(self):
        # 2 of 11 genuine (6 texts, 5 emails) = 18%, under the 20% limit.
        _, m = self.run_metrics(self.set_verdicts(perfect_rows(), {19: "Suspicious", 22: "Likely scam"}))
        self.assertEqual(m["false_alarm_ids"], [19, 22])
        self.assertEqual(m["gate"], "Ready for human review")
        # 3 of 11 = 27%, over the limit.
        _, m = self.run_metrics(self.set_verdicts(perfect_rows(), {19: "Suspicious", 22: "Likely scam", 35: "Suspicious"}))
        self.assertEqual(m["false_alarm_ids"], [19, 22, 35])
        self.assertEqual(m["gate_reasons"], ["False alarm rate: 27% (limit 20%)"])

    def test_cant_tell_on_genuine_is_unsure(self):
        _, m = self.run_metrics(self.set_verdicts(perfect_rows(), {20: "Can't tell"}))
        self.assertEqual(m["overall"]["unsure"], 1)
        self.assertEqual(m["false_alarm_ids"], [])

    def test_exact_match_below_threshold(self):
        # 13 non-exact, non-missed changes: 27/40 = 68%.
        changes = {14: "Likely scam", 16: "Likely scam", 10: "Likely scam", 11: "Likely scam",
                   18: "Can't tell", 20: "Can't tell", 24: "Suspicious", 25: "Suspicious",
                   26: "Suspicious", 27: "Suspicious", 28: "Suspicious", 30: "Suspicious", 31: "Suspicious"}
        _, m = self.run_metrics(self.set_verdicts(perfect_rows(), changes))
        self.assertEqual(m["overall"]["exact"], 27)
        self.assertEqual(m["gate"], "Needs fixes")
        self.assertEqual(m["gate_reasons"], ["Exact match: 68% (minimum 70%)"])

    def test_error_rows_counted_but_never_ready(self):
        rows = self.set_verdicts(perfect_rows(), {3: "ERROR"})
        _, m = self.run_metrics(rows)
        self.assertEqual((m["total"], m["scored"]), (40, 39))
        self.assertEqual(m["by_category"]["Obvious scam"]["total"], 13)
        self.assertEqual(m["by_channel"]["Text message"]["error"], 1)
        self.assertEqual(sum(m["overall"].values()), 39)
        self.assertEqual(m["gate"], "Needs fixes")
        self.assertEqual(m["gate_reasons"], ["ERROR rows: 1 not scored (ids [3])"])

    def test_backend_defaults_to_cli_and_must_be_single(self):
        _, m = self.run_metrics(perfect_rows())
        self.assertEqual(m["backend"], "cli")
        rows = perfect_rows()
        rows[0]["backend"] = "api"
        code, m = self.run_metrics(rows)
        self.assertNotEqual(code, 0)
        self.assertIn("more than one backend", m["error"])

    def test_uses_latest_run_only(self):
        old = self.set_verdicts(perfect_rows("run-old"), {1: "Looks safe"})
        _, m = self.run_metrics(old + perfect_rows("run-new"))
        self.assertEqual(m["run_id"], "run-new")
        self.assertEqual(m["gate"], "Ready for human review")

    def test_corrupt_line_fails_and_writes_nothing(self):
        self.run_metrics(perfect_rows())  # leaves a metrics.json behind
        lines = [json.dumps(r) for r in perfect_rows()]
        lines[7] = lines[7][:30]
        code, m = self.run_metrics(raw="\n".join(lines))
        self.assertNotEqual(code, 0)
        self.assertEqual(m, {"error": "run log line 8 is not valid JSON"})
        self.assertFalse(self.out.exists())

    def test_empty_log_fails(self):
        code, m = self.run_metrics(raw="")
        self.assertNotEqual(code, 0)
        self.assertEqual(m, {"error": "run log is empty"})

    def test_incomplete_run_fails(self):
        code, m = self.run_metrics(perfect_rows()[:-1])
        self.assertNotEqual(code, 0)
        self.assertIn("missing [40]", m["error"])

    def test_results_by_channel(self):
        # A missed email scam blocks the whole release, like any other missed obvious scam.
        _, m = self.run_metrics(self.set_verdicts(perfect_rows(), {26: "Looks safe", 32: "Likely scam"}))
        self.assertEqual((m["by_channel"]["Text message"]["total"], m["by_channel"]["Email"]["total"]), (25, 15))
        self.assertEqual(m["by_channel"]["Text message"]["exact"], 25)
        email = m["by_channel"]["Email"]
        self.assertEqual((email["exact"], email["missed"], email["close"]), (13, 1, 1))
        self.assertEqual(m["gate"], "Blocked")

    def write_key(self, rows, header="id,channel,category,expected_label,why_it_is_hard"):
        path = self.dir / "key.csv"
        path.write_text(header + "\n" + "\n".join(rows) + "\n")
        return path

    def test_key_without_channel_column_is_all_text_messages(self):
        key = compute_metrics.load_key(self.write_key(["1,Obvious scam,Likely scam,x"],
                                                      header="id,category,expected_label,why_it_is_hard"))
        self.assertEqual(key[1]["channel"], "Text message")

    def test_unknown_channel_fails(self):
        with self.assertRaisesRegex(compute_metrics.MetricsError, "unknown channel 'Fax'"):
            compute_metrics.load_key(self.write_key(["1,Fax,Obvious scam,Likely scam,x"]))

    def test_output_has_exact_keys(self):
        _, m = self.run_metrics(perfect_rows())
        self.assertEqual(list(m), ["run_id", "prompt_version", "model", "backend", "timestamp", "total", "scored",
                                   "overall", "by_category", "by_channel", "missed_ids", "false_alarm_ids",
                                   "gate", "gate_reasons"])
        self.assertEqual(list(m["by_category"]), ["Obvious scam", "Subtle scam", "Genuine", "Ambiguous"])
        self.assertEqual(list(m["by_channel"]), ["Text message", "Email"])
        self.assertNotIn("Approved", json.dumps(m))


if __name__ == "__main__":
    unittest.main()
