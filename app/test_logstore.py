"""Tests for the file log store.

Run from the project folder:  .venv/bin/python -m unittest app.test_logstore -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import logstore  # noqa: E402


class FileStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = logstore.FileLogStore(self.tmp.name)

    def test_append_and_read(self):
        self.store.append("checks", {"check_id": "a", "timestamp": "2026-10-06T23:59:00+00:00"}, doc_id="a")
        self.store.append("checks", {"check_id": "b", "timestamp": "2026-10-07T09:00:00+00:00"}, doc_id="b")
        self.assertEqual(len(self.store.read_all("checks")), 2)
        self.assertEqual([r["check_id"] for r in self.store.read_since("checks", "2026-10-07")], ["b"])
        self.assertTrue(self.store.exists("checks", "check_id", "b"))
        self.assertFalse(self.store.exists("checks", "check_id", "zzz"))
        self.assertEqual(self.store.read_all("signoffs"), [])

    def test_appends_never_rewrite_earlier_lines(self):
        self.store.append("feedback", {"answer": "yes"})
        first = (Path(self.tmp.name) / "feedback.jsonl").read_text()
        self.store.append("feedback", {"answer": "no"})
        self.assertTrue((Path(self.tmp.name) / "feedback.jsonl").read_text().startswith(first))


if __name__ == "__main__":
    unittest.main()
