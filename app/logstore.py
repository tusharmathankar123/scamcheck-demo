"""Append-only storage for the app's logs: live checks, feedback and sign-offs.

FileLogStore writes JSON-lines files (app/logs/*.jsonl by default; on a host, point
SCAMCHECK_LOG_DIR at a persistent disk). Records are only ever appended.

Logs: "checks", "feedback", "signoffs".
"""
import json
import threading
from pathlib import Path


class FileLogStore:
    kind = "file"

    def __init__(self, folder):
        self.folder = Path(folder)
        self.lock = threading.Lock()

    def _path(self, name):
        return self.folder / (name + ".jsonl")

    def append(self, name, record, doc_id=None):
        self.folder.mkdir(parents=True, exist_ok=True)
        with self.lock, self._path(name).open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read_all(self, name):
        path = self._path(name)
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def read_since(self, name, timestamp_prefix):
        """Records whose ISO timestamp is on or after the given day (YYYY-MM-DD)."""
        return [r for r in self.read_all(name) if str(r.get("timestamp", "")) >= timestamp_prefix]

    def find(self, name, key, value):
        """The first record whose key equals value, or None."""
        return next((r for r in self.read_all(name) if r.get(key) == value), None)

    def exists(self, name, key, value):
        return self.find(name, key, value) is not None
