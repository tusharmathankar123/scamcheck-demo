#!/usr/bin/env python3
"""Release identity for ScamCheck: one short ID for everything that affects behaviour or controls.

The ID changes when any of these change, and then every sign-off must be given again:
  - the checker's instructions (prompt fingerprint), model and backend
  - the scoring code and thresholds, and the test set
  - the code that runs checks and controls access
  - the declared deployment target (host and region, from decision.json)
Documentation, styling and the Git commit itself do not change the ID; the commit is recorded alongside.

Prints the release as JSON and writes out/release.json. Synthetic data only.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import run_checks  # noqa: E402

# The agent profile and the kit that reads it set the labels, scoring rules and sign-off roles, so they count as code.
CODE_FILES = ["run_checks.py", "app/server.py", "app/access.py", "app/logstore.py", "governance/compute_metrics.py",
              "governance/kit.py", "governance/profile.json"]
TEST_SET_FILES = ["governance/answer_key.csv", "checker/messages.csv"]


def sha256_files(paths, root=ROOT):
    h = hashlib.sha256()
    for rel in paths:
        h.update(rel.encode("utf-8") + b"\0")
        h.update((root / rel).read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def git_commit(root=ROOT):
    """The deployed commit if the host provides it, otherwise the local one (marked if uncommitted changes exist)."""
    if os.environ.get("RENDER_GIT_COMMIT"):
        return os.environ["RENDER_GIT_COMMIT"][:12]
    try:
        commit = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=root, capture_output=True,
                                text=True, check=True).stdout.strip()
        # Generated card files don't count as uncommitted changes to the release.
        dirty = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)governance/out"], cwd=root,
                               capture_output=True, text=True).stdout.strip()
        return commit + ("+uncommitted" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def build_release(root=ROOT, decision=None):
    decision = decision if decision is not None else json.loads((root / "governance" / "decision.json").read_text())
    deployment = decision["deployment"]
    identity = {
        "prompt_version": hashlib.sha256((root / "checker/.claude/agents/scamcheck.md").read_bytes()).hexdigest(),
        "model": run_checks.API_MODEL,
        "backend": deployment["backend"],
        "thresholds": hashlib.sha256((root / "governance/thresholds.json").read_bytes()).hexdigest(),
        "test_set": sha256_files(TEST_SET_FILES, root),
        "code": sha256_files(CODE_FILES, root),
        "host": deployment["host"],
        "region": deployment["region"],
    }
    release_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    return {"release_id": release_id, "identity": identity, "commit": git_commit(root)}


def main():
    release = build_release()
    out = HERE / "out" / "release.json"
    out.parent.mkdir(exist_ok=True)
    text = json.dumps(release, indent=2)
    out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
