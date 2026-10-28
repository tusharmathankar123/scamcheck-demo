"""Tests for the release ID, the code-built facts and claims, and the rendered card.

Run from governance/:  ../.venv/bin/python -m unittest test_build_card -v
"""
import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import build_card
import build_facts
import release as rel

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DECISION = json.loads((HERE / "decision.json").read_text())
EXPECTED = {int(r["id"]): r["expected_label"] for r in csv.DictReader((HERE / "answer_key.csv").open(encoding="utf-8"))}
SUITES_OK = [{"suite": s[0], "target": s[2], "tests": 1, "passed": True} for s in build_facts.SUITES]


class ReleaseIdTest(unittest.TestCase):
    """The ID must change for anything that affects behaviour or controls, and only for that."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for rel_path in ["checker/.claude/agents/scamcheck.md", "governance/thresholds.json", "app/static/style.css",
                         *rel.CODE_FILES, *rel.TEST_SET_FILES]:
            (self.root / rel_path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel_path, self.root / rel_path)
        self.base = rel.build_release(self.root, DECISION)["release_id"]

    def change(self, rel_path, extra="\n# changed\n"):
        p = self.root / rel_path
        p.write_text(p.read_text() + extra)
        return rel.build_release(self.root, DECISION)["release_id"]

    def test_stable_when_nothing_changes(self):
        self.assertEqual(rel.build_release(self.root, DECISION)["release_id"], self.base)

    def test_changes_with_instructions_scoring_test_set_and_code(self):
        for path in ("checker/.claude/agents/scamcheck.md", "governance/thresholds.json",
                     "governance/answer_key.csv", "app/server.py", "governance/compute_metrics.py",
                     "governance/kit.py", "governance/profile.json"):
            with self.subTest(path=path):
                self.assertNotEqual(self.change(path, "\n"), self.base)

    def test_changes_with_host(self):
        moved = json.loads(json.dumps(DECISION))
        moved["deployment"]["region"] = "Oregon (US)"
        self.assertNotEqual(rel.build_release(self.root, moved)["release_id"], self.base)

    def test_styling_does_not_change_it(self):
        self.assertEqual(self.change("app/static/style.css"), self.base)


class FactsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / "runs.jsonl"
        self.ident = rel.build_release(ROOT, DECISION)["identity"]

    def write_runs(self, n, changes=None, drop=None):
        lines = []
        for k in range(n):
            for mid in sorted(EXPECTED):
                row = {"run_id": "run-%d" % k, "message_id": mid, "verdict": EXPECTED[mid],
                       "model": self.ident["model"], "prompt_version": self.ident["prompt_version"],
                       "backend": self.ident["backend"], "request_id": "req_%d_%d" % (k, mid),
                       "timestamp": "2026-10-07T12:%02d:%02d+00:00" % (k, mid)}
                if changes and k == n - 1 and mid in changes:
                    row["verdict"] = changes[mid]
                if drop and k == 0 and mid == 1:
                    row.pop(drop)
                lines.append(json.dumps(row))
        self.log.write_text("\n".join(lines) + "\n")

    def facts(self, suites=SUITES_OK):
        f = build_facts.build(run_tests=lambda: suites, log_path=self.log)
        return f, {c["id"]: c["status"] for c in f["claims"]}

    def test_three_good_runs(self):
        self.write_runs(3)
        f, s = self.facts()
        self.assertEqual(s, {"C1": "pass", "C2": "pass", "C3": "pass", "C4": "pass", "C5": "partial", "C6": "open"})
        self.assertFalse(f["logging"]["stores_message_text"])
        self.assertIn("message_sha256", f["logging"]["fields"])

    def test_too_few_runs_is_only_partly_proven(self):
        self.write_runs(1)
        _, s = self.facts()
        self.assertEqual(s["C1"], "partial")

    def test_missed_scam_fails_c1_and_c2(self):
        self.write_runs(3, changes={5: "Looks safe"})
        f, s = self.facts()
        self.assertEqual((s["C1"], s["C2"]), ("fail", "fail"))
        self.assertEqual([x["id"] for x in f["failures"]], [5])

    def test_less_cautious_mistake_is_only_partly_safe(self):
        self.write_runs(3, changes={24: "Looks safe"})  # expected Can't tell: a less cautious mistake, not a missed scam
        _, s = self.facts()
        self.assertEqual(s["C2"], "partial")

    def test_failures_say_which_way_they_lean(self):
        self.write_runs(3, changes={10: "Likely scam", 40: "Looks safe"})
        f, _ = self.facts()
        lean = {x["id"]: (x["channel"], x["direction"]) for x in f["failures"]}
        self.assertEqual(lean, {10: ("Text message", "more cautious"), 40: ("Email", "less cautious")})
        card = build_card.render(f)
        self.assertIn("wrong level, more cautious", card)
        self.assertIn("ID 40 (Ambiguous, email)", card)

    def test_limitations_on_the_card_come_from_the_facts(self):
        self.write_runs(3)
        f, _ = self.facts()
        self.assertEqual([s["source"] for s in f["scope_limits"]],
                         ["answer_key.csv", "app/server.py, compose_message"])
        self.assertIn("40 synthetic items (25 text messages, 15 emails)", f["scope_limits"][0]["text"])
        card = build_card.render(f)
        for s in f["scope_limits"]:
            self.assertIn(s["text"], card)

    def test_missing_request_id_breaks_traceability(self):
        self.write_runs(3, drop="request_id")
        _, s = self.facts()
        self.assertEqual(s["C4"], "fail")

    def test_failing_suite_is_reported(self):
        self.write_runs(3)
        broken = [dict(x, passed=(x["target"] != "test_run_checks")) for x in SUITES_OK]
        _, s = self.facts(broken)
        self.assertEqual((s["C2"], s["C3"]), ("partial", "fail"))

    def test_card_renders_every_section_with_its_source(self):
        self.write_runs(3)
        f, _ = self.facts()
        card = build_card.render(f)
        self.assertIn("Release `%s`" % f["release"]["release_id"], card)
        self.assertIn("15 November 2026", card)
        for n in range(1, 12):
            self.assertIn("## %d. " % n, card)
        self.assertEqual(card.count("_Source: "), 11)
        self.assertIn("## 11. Sign-off", card)
        self.assertNotRegex(card.lower(), r"\b(approved|compliant)\b")

    def test_agent_output_only_shown_for_the_same_release(self):
        self.write_runs(3)
        f, _ = self.facts()
        rid = f["release"]["release_id"]
        folder = Path(self.tmp.name)
        (folder / "agent_check.md").write_text("Checked release: %s\n- C1: Supported — matches the log.\nIssues: none\n" % rid)
        (folder / "limitations_draft.md").write_text("Checked release: 00000000\n- An explanation for another release.\n")
        card = build_card.render(f, agent_folder=folder)
        self.assertIn("- C1: Supported — matches the log.", card)
        self.assertNotIn("another release", card)
        self.assertIn("Not yet drafted for release `%s`" % rid, card)


if __name__ == "__main__":
    unittest.main()
