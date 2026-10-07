#!/usr/bin/env python3
"""Rebuilds the Governance Card in the only safe order:

  1. build_facts.py         every fact and claim status, from code, logs and tests
  2. build_card.py --draft  the card without any AI sections
  3. governance agent       checks the draft against the raw files; writes its check and the limitations draft
  4. build_card.py          the final card, with the agent's sections if they are for this release

Run from governance/ with the project's .venv:  ../.venv/bin/python refresh_card.py
Needs the Claude Code CLI signed in, and this folder trusted (for the agent's permission rules).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"


def step(title, cmd):
    print("==", title, flush=True)
    subprocess.run(cmd, cwd=HERE, check=True)


def main():
    py = sys.executable
    step("1. facts", [py, "build_facts.py"])
    for name in ("agent_check.md", "limitations_draft.md"):
        (OUT / name).unlink(missing_ok=True)  # never let an old check sit beside a new draft
    step("2. draft card", [py, "build_card.py", "--draft"])
    claude = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    print("== 3. governance agent (checker)", flush=True)
    proc = subprocess.run([claude, "-p", "--agent", "governance", "--output-format", "json", "--strict-mcp-config",
                           "--setting-sources", "project", "Check the Governance Card now."],
                          cwd=HERE, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    try:
        run = json.loads(proc.stdout)
        print("   turns {}, cost ${:.2f}, blocked tool calls {}".format(
            run.get("num_turns"), run.get("total_cost_usd") or 0, len(run.get("permission_denials", []))))
    except ValueError:
        print("   the agent did not return a result:", (proc.stdout or proc.stderr)[:300])
    step("4. final card", [py, "build_card.py"])


if __name__ == "__main__":
    main()
