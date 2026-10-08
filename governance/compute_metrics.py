#!/usr/bin/env python3
"""Plain-code metrics and gate for an agent wrapped by the governance kit.

Joins the latest run in inbox/runs.jsonl to answer_key.csv, classifies each
item, applies the gate from thresholds.json, prints the metrics JSON to
stdout and saves the same JSON to out/metrics.json.

The labels, categories and scoring rules come from the agent's profile
(profile.json; see kit.py). For ScamCheck: only an exact match passes, a scam
flagged at the wrong level is "close" (a fail), and a scam rated Can't tell or
Looks safe is "missed".

On any failure it prints {"error": "..."}, exits non-zero and leaves no
out/metrics.json. Synthetic data only. Never outputs "Approved".
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import kit

HERE = Path(__file__).resolve().parent
OUTCOMES = ["exact", "close", "missed", "false_alarm", "unsure"]
THRESHOLD_KEYS = [
    "blocked_if_missed_in_blocking_category_over",
    "needs_fixes_if_missed_over",
    "needs_fixes_if_false_alarm_rate_over",
    "needs_fixes_if_exact_match_below",
]
_profile = None


def profile():
    """The agent profile (profile.json), loaded once."""
    global _profile
    if _profile is None:
        _profile = kit.load()
    return _profile


class MetricsError(Exception):
    pass


def classify(expected, verdict, prof=None):
    return (prof or profile()).classify(expected, verdict)


def load_key(path, prof=None):
    prof = prof or profile()
    if not path.exists():
        raise MetricsError(f"answer key not found: {path.name}")
    key = {}
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for n, row in enumerate(rows, start=2):
        try:
            mid = int(row["id"])
        except (KeyError, TypeError, ValueError):
            raise MetricsError(f"answer key line {n}: bad id")
        if row.get("category") not in prof.categories:
            raise MetricsError(f"answer key line {n}: unknown category {row.get('category')!r}")
        if row.get("expected_label") not in prof.labels:
            raise MetricsError(f"answer key line {n}: unknown expected label {row.get('expected_label')!r}")
        if mid in key:
            raise MetricsError(f"answer key line {n}: duplicate id {mid}")
        key[mid] = {"category": row["category"], "expected": row["expected_label"]}
        if prof.channels:
            channel = row.get("channel") or prof.channels[0]  # keys written before channels existed
            if channel not in prof.channels:
                raise MetricsError(f"answer key line {n}: unknown channel {channel!r}")
            key[mid]["channel"] = channel
    if not key:
        raise MetricsError("answer key is empty")
    return key


def load_latest_run(path, prof=None):
    prof = prof or profile()
    if not path.exists():
        raise MetricsError(f"run log not found: {path.name}")
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            raise MetricsError(f"run log line {n} is not valid JSON")
        if not isinstance(row, dict):
            raise MetricsError(f"run log line {n} is not a JSON object")
        for field in ("run_id", "message_id", "verdict", "model", "prompt_version", "timestamp"):
            if field not in row:
                raise MetricsError(f"run log line {n} is missing {field}")
        if not isinstance(row["message_id"], int):
            raise MetricsError(f"run log line {n}: message_id is not an integer")
        if row["verdict"] not in set(prof.labels) | {"ERROR"}:
            raise MetricsError(f"run log line {n}: unknown verdict {row['verdict']!r}")
        rows.append(row)
    if not rows:
        raise MetricsError("run log is empty")
    run_id = rows[-1]["run_id"]
    return run_id, [r for r in rows if r["run_id"] == run_id]


def load_thresholds(path):
    if not path.exists():
        raise MetricsError(f"thresholds not found: {path.name}")
    try:
        t = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise MetricsError("thresholds.json is not valid JSON")
    for k in THRESHOLD_KEYS:
        if not isinstance(t.get(k), (int, float)) or isinstance(t.get(k), bool):
            raise MetricsError(f"thresholds.json: {k} missing or not a number")
    return t


def single(rows, field, default=None):
    values = {r.get(field, default) for r in rows}
    if len(values) != 1:
        raise MetricsError(f"run has more than one {field}: {sorted(map(str, values))}")
    return values.pop()


def compute(log_path, key_path, thresholds_path, prof=None):
    prof = prof or profile()
    key = load_key(key_path, prof)
    thresholds = load_thresholds(thresholds_path)
    run_id, rows = load_latest_run(log_path, prof)
    return score_run(run_id, rows, key, thresholds, prof)


def score_run(run_id, rows, key, thresholds, prof=None):
    """Score one run's rows against the answer key and apply the gate."""
    prof = prof or profile()
    ids = [r["message_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise MetricsError(f"run {run_id} has duplicate message ids")
    if set(ids) != set(key):
        missing, extra = sorted(set(key) - set(ids)), sorted(set(ids) - set(key))
        raise MetricsError(f"run {run_id} does not match the answer key (missing {missing}, unknown {extra})")

    overall = {o: 0 for o in OUTCOMES}
    by_category = {c: {"total": 0, **{o: 0 for o in OUTCOMES}} for c in prof.categories}
    by_channel = {c: {"total": 0, "error": 0, **{o: 0 for o in OUTCOMES}} for c in prof.channels}
    missed_ids, false_alarm_ids, error_ids = [], [], []
    for r in rows:
        k = key[r["message_id"]]
        by_category[k["category"]]["total"] += 1
        channel = by_channel.get(k.get("channel"))
        if channel is not None:
            channel["total"] += 1
        if r["verdict"] == "ERROR":
            error_ids.append(r["message_id"])
            if channel is not None:
                channel["error"] += 1
            continue
        outcome = prof.classify(k["expected"], r["verdict"])
        overall[outcome] += 1
        by_category[k["category"]][outcome] += 1
        if channel is not None:
            channel[outcome] += 1
        if outcome == "missed":
            missed_ids.append(r["message_id"])
        elif outcome == "false_alarm":
            false_alarm_ids.append(r["message_id"])

    total = len(rows)
    scored = total - len(error_ids)
    if scored == 0:
        raise MetricsError(f"run {run_id} has no scored messages (all ERROR)")

    t = thresholds
    reasons = []
    missed_blocking = by_category[prof.blocking_category]["missed"]
    blocked = missed_blocking > t["blocked_if_missed_in_blocking_category_over"]
    if blocked:
        reasons.append(f"{prof.terms['missed_blocking']}: {missed_blocking} (limit {t['blocked_if_missed_in_blocking_category_over']})")
    if overall["missed"] > t["needs_fixes_if_missed_over"]:
        reasons.append(f"Missed {prof.terms['positives']}: {overall['missed']} (limit {t['needs_fixes_if_missed_over']})")
    # False alarm rate: share of items expected to be cleared (negative label) that were flagged.
    negative_total = sum(1 for r in rows if key[r["message_id"]]["expected"] in prof.negative)
    if negative_total:
        fa_rate = overall["false_alarm"] / negative_total
        if fa_rate > t["needs_fixes_if_false_alarm_rate_over"]:
            reasons.append(f"False alarm rate: {fa_rate:.0%} (limit {t['needs_fixes_if_false_alarm_rate_over']:.0%})")
    exact_rate = overall["exact"] / scored
    if exact_rate < t["needs_fixes_if_exact_match_below"]:
        reasons.append(f"Exact match: {exact_rate:.0%} (minimum {t['needs_fixes_if_exact_match_below']:.0%})")
    if error_ids:
        reasons.append(f"ERROR rows: {len(error_ids)} not scored (ids {sorted(error_ids)})")

    gate = "Blocked" if blocked else ("Needs fixes" if reasons else "Ready for human review")

    return {
        "run_id": run_id,
        "prompt_version": single(rows, "prompt_version"),
        "model": single(rows, "model"),
        "backend": single(rows, "backend", "cli"),  # rows before the API backend existed are cli
        "timestamp": min(r["timestamp"] for r in rows),
        "total": total,
        "scored": scored,
        "overall": overall,
        "by_category": by_category,
        "by_channel": by_channel,
        "missed_ids": sorted(missed_ids),
        "false_alarm_ids": sorted(false_alarm_ids),
        "gate": gate,
        "gate_reasons": reasons,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--log", type=Path, default=HERE / "inbox" / "runs.jsonl")
    p.add_argument("--key", type=Path, default=HERE / "answer_key.csv")
    p.add_argument("--thresholds", type=Path, default=HERE / "thresholds.json")
    p.add_argument("--out", type=Path, default=HERE / "out" / "metrics.json")
    args = p.parse_args(argv)
    try:
        metrics = compute(args.log, args.key, args.thresholds)
    except MetricsError as e:
        if args.out.exists():
            args.out.unlink()  # never leave stale metrics behind a failure
        print(json.dumps({"error": str(e)}))
        return 1
    text = json.dumps(metrics, indent=2, ensure_ascii=False)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
