#!/usr/bin/env python3
"""Builds every fact on the Governance Card from code, logs and tests. No AI is involved here.

Reads: release identity (release.py), decision.json (human-owned), inbox/runs.jsonl,
answer_key.csv, thresholds.json and evidence/*.json. Runs the automated test suites and
one fake check through the real server code to see exactly what the app logs.
Writes out/facts.json. Run with the project's .venv Python so every test suite can run.
Synthetic data only.
"""
import csv
import json
import re
import subprocess
import sys
import tempfile
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import compute_metrics as cm  # noqa: E402
import release as rel  # noqa: E402

CAUTION = {"Looks safe": 0, "Can't tell": 1, "Suspicious": 2, "Likely scam": 3}
MIN_BASELINE_RUNS = 3
TRACE_FIELDS = ["run_id", "message_id", "verdict", "model", "prompt_version", "backend", "timestamp"]
SUITES = [  # (name, working folder, unittest target)
    ("Scoring and gate", HERE, "test_compute_metrics"),
    ("Checker request and reply checks", ROOT, "test_run_checks"),
    ("Sign-in, limits and headers", ROOT, "app.test_server"),
    ("Log store", ROOT, "app.test_logstore"),
    ("Release ID and card", HERE, "test_build_card"),
]


def baseline_runs(release, key, thresholds, log_path):
    """Every complete run whose prompt, model and backend match this release, oldest first."""
    ident = release["identity"]
    runs = OrderedDict()
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (row.get("prompt_version") == ident["prompt_version"] and row.get("model") == ident["model"]
                and row.get("backend", "cli") == ident["backend"]):
            runs.setdefault(row["run_id"], []).append(row)
    scored, skipped = [], []
    for run_id, rows in runs.items():
        try:
            scored.append((run_id, rows, cm.score_run(run_id, rows, key, thresholds)))
        except cm.MetricsError as e:
            skipped.append({"run_id": run_id, "reason": str(e)})
    return scored, skipped


def run_suites():
    results = []
    for name, cwd, target in SUITES:
        proc = subprocess.run([sys.executable, "-m", "unittest", target], cwd=cwd, capture_output=True, text=True)
        tail = (proc.stderr or proc.stdout).strip().splitlines()
        ran = next((int(m.group(1)) for l in tail for m in [re.match(r"Ran (\d+) test", l)] if m), 0)
        results.append({"suite": name, "target": target, "tests": ran, "passed": proc.returncode == 0})
    return results


def logged_check_fields():
    """Send one fake check through the real server code and report which fields it stores."""
    sys.path.insert(0, str(ROOT / "app"))
    import server  # noqa: E402

    fake = {"verdict": "Suspicious", "confidence": "low", "reasons": ["a", "b", "c"], "next_steps": ["x"],
            "model": "fake", "models_used": ["fake"], "backend": "fake", "endpoint": None, "request_id": None, "error": None}
    real = server.run_checks.check_message
    server.run_checks.check_message = lambda *a, **k: dict(fake)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            server.configure({"SCAMCHECK_LOG_DIR": tmp, "SCAMCHECK_ACCESS_CODE": "fact-check-code"})
            message = "SYNTHETIC-PROBE-MESSAGE do not store"
            server.check({"message": message}, "probe-device")
            record = server.CONFIG["store"].read_all("checks")[0]
    finally:
        server.run_checks.check_message = real
    return {"fields": sorted(record), "stores_message_text": any(message in str(v) for v in record.values())}


def claim(cid, text, status, proven_by, owner, evidence):
    return {"id": cid, "claim": text, "status": status, "proven_by": proven_by, "owner": owner, "evidence": evidence}


def build(root=ROOT, run_tests=run_suites, log_path=None):
    """run_tests and log_path can be swapped by the card's own tests (which must not re-run themselves)."""
    decision = json.loads((HERE / "decision.json").read_text(encoding="utf-8"))
    release = rel.build_release(root, decision)
    key = cm.load_key(HERE / "answer_key.csv")
    thresholds = cm.load_thresholds(HERE / "thresholds.json")
    with (HERE / "answer_key.csv").open(encoding="utf-8") as f:
        why_hard = {int(r["id"]): r.get("why_it_is_hard", "") for r in csv.DictReader(f)}
    scored, skipped = baseline_runs(release, key, thresholds, log_path or HERE / "inbox" / "runs.jsonl")
    independence = json.loads((HERE / "evidence" / "independence_tests.json").read_text(encoding="utf-8"))["tests"]
    hosted = json.loads((HERE / "evidence" / "hosted_checks.json").read_text(encoding="utf-8"))
    suites = run_tests()
    suite_ok = {s["target"]: s["passed"] for s in suites}
    logging = logged_check_fields()

    runs = [{"run_id": rid, "timestamp": m["timestamp"], "exact": m["overall"]["exact"], "scored": m["scored"],
             "missed": m["overall"]["missed"], "false_alarm": m["overall"]["false_alarm"], "gate": m["gate"]}
            for rid, _, m in scored]
    latest = scored[-1][2] if scored else None
    latest_rows = scored[-1][1] if scored else []

    # Failures in the latest run, and how cautious every failure was across all baseline runs.
    failures = []
    for r in sorted(latest_rows, key=lambda r: r["message_id"]):
        exp = key[r["message_id"]]["expected"]
        outcome = "error" if r["verdict"] == "ERROR" else cm.classify(exp, r["verdict"])
        if outcome != "exact":
            direction = None
            if r["verdict"] in CAUTION and r["verdict"] != exp:
                direction = "more cautious" if CAUTION[r["verdict"]] > CAUTION[exp] else "less cautious"
            failures.append({"id": r["message_id"], "category": key[r["message_id"]]["category"],
                             "channel": key[r["message_id"]].get("channel"), "expected": exp,
                             "verdict": r["verdict"], "outcome": outcome, "direction": direction,
                             "why_hard": why_hard.get(r["message_id"], "")})
    less_cautious = sum(1 for _, rows, _ in scored for r in rows
                        if r["verdict"] in CAUTION and CAUTION[r["verdict"]] < CAUTION[key[r["message_id"]]["expected"]])
    by_id = {}
    for _, rows, _ in scored:
        for r in rows:
            by_id.setdefault(r["message_id"], []).append(r["verdict"])
    changed = [{"id": mid, "verdicts": v} for mid, v in sorted(by_id.items()) if len(set(v)) > 1]
    missing_trace = sum(1 for _, rows, _ in scored for r in rows
                        if any(r.get(f) in (None, "") for f in TRACE_FIELDS)
                        or (release["identity"]["backend"] == "api" and not r.get("request_id")))
    total_rows = sum(len(rows) for _, rows, _ in scored)

    # ----- the six claims -----
    claims = []
    gates_ok = bool(scored) and all(r["gate"] == "Ready for human review" for r in runs)
    exact_range = "{:.0%}–{:.0%}".format(min(r["exact"] / r["scored"] for r in runs), max(r["exact"] / r["scored"] for r in runs)) if runs else "n/a"
    c1 = "pass" if gates_ok and len(runs) >= MIN_BASELINE_RUNS else ("partial" if gates_ok else "fail")
    claims.append(claim("C1", "It does the job: on the fixed test set it meets the thresholds in thresholds.json",
                        c1, "code", "Fraud",
                        ["{} baseline run(s) for this release; every gate: {}".format(len(runs), ", ".join(sorted({r["gate"] for r in runs})) or "none"),
                         "Exact match {} (minimum {:.0%})".format(exact_range, thresholds["needs_fixes_if_exact_match_below"])]))
    missed_total = sum(r["missed"] for r in runs)
    c2 = "fail" if missed_total or not runs else ("pass" if less_cautious == 0 and suite_ok.get("test_run_checks") else "partial")
    claims.append(claim("C2", "When it is wrong, it is wrong safely: no scam called safe, and mistakes lean cautious",
                        c2, "code + tests", "Fraud",
                        ["Missed scams across {} run(s): {}".format(len(runs), missed_total),
                         "Failures less cautious than expected: {} of {} verdicts".format(less_cautious, total_rows),
                         "Unreadable or refused replies become ERROR and are shown as Can't tell (automated test: {})".format(
                             "passing" if suite_ok.get("test_run_checks") else "NOT passing")]))
    ind_ok = all(t["result"] == "pass" for t in independence)
    auto_ok = suite_ok.get("test_run_checks") and suite_ok.get("test_compute_metrics")
    claims.append(claim("C3", "It could not cheat, and the reviewer could not interfere",
                        "pass" if ind_ok and auto_ok else "fail", "tests + build team", "Technology",
                        ["Independence tests passed: {} of {} (manual, {})".format(
                            sum(t["result"] == "pass" for t in independence), len(independence),
                            ", ".join(sorted({t["date"] for t in independence}))),
                         "Automated re-checks passing: no tools in the checker's request; a corrupt log stops the scoring"]))
    claims.append(claim("C4", "Every number traces back to a logged run, and any change is detectable",
                        "pass" if scored and missing_trace == 0 else "fail", "code", "Technology",
                        ["{} of {} baseline verdicts carry run, message, model, prompt fingerprint, backend, time{}".format(
                            total_rows - missing_trace, total_rows,
                            " and API request ID" if release["identity"]["backend"] == "api" else ""),
                         "Release ID {} changes if the instructions, model, scoring, test set, code or host change".format(
                             release["release_id"])]))
    hosted_ok = all(c["result"] == "pass" for c in hosted["checks"])
    retention_open = any(v is None for k, v in decision["retention"].items() if not k.startswith("_"))
    c5 = "fail" if not (hosted_ok and suite_ok.get("app.test_server")) or logging["stores_message_text"] else (
        "partial" if retention_open else "pass")
    claims.append(claim("C5", "It is operated under control, and we know where data goes",
                        c5, "tests + build team + people", "Data Protection",
                        ["Hosted checks passed: {} of {} (HTTPS, sign-in, headers, lockout, phone)".format(
                            sum(c["result"] == "pass" for c in hosted["checks"]), len(hosted["checks"])),
                         "A probe check through the real server code stored message text: {}".format(
                             "YES" if logging["stores_message_text"] else "no"),
                         "Retention periods: {}".format("not yet set (Data Protection)" if retention_open else "set")]))
    claims.append(claim("C6", "Named people are accountable for this exact release",
                        "open", "people", "All five roles",
                        ["Sign-offs count only for release {}; they are recorded in the live app".format(release["release_id"])]))

    # What the test set and the checker's input can't show, worked out from the answer key and the server code.
    channels = OrderedDict()
    for k in key.values():
        channels[k.get("channel", "item")] = channels.get(k.get("channel", "item"), 0) + 1
    scope_limits = [{
        "text": "The test set is {} synthetic items ({}); it says little about real-world traffic, other languages "
                "or new scam types.".format(len(key), ", ".join("{} {}{}".format(n, c.lower(), "" if n == 1 else "s") for c, n in channels.items())),
        "source": "answer_key.csv"}]
    if "Email" in channels:
        scope_limits.append({
            "text": "Emails are checked from pasted text only: the server passes on the From, Reply-To and Subject the "
                    "person typed, plus the email text. The checker can't see sender authentication (SPF, DKIM, DMARC), "
                    "where links really lead, or what an attachment contains, and pasted sender lines can be faked.",
            "source": "app/server.py, compose_message"})

    data_flow = [
        {"where": "Your phone or browser", "what": "The app's pages for offline use. No messages, verdicts or results.",
         "retention": "Until the app or browser data is cleared", "source": "code (service worker never caches /api/)"},
        {"where": decision["deployment"]["edge"], "what": "Every request passes through, encrypted (HTTPS)",
         "retention": "Not stored by the app", "source": "hosting setup"},
        {"where": "{}, {}".format(decision["deployment"]["host"], decision["deployment"]["region"]),
         "what": "Check log fields: " + ", ".join(logging["fields"]) + ". Also feedback (yes/no) and sign-off names.",
         "retention": decision["retention"]["app_logs"] or "Not yet set (Data Protection)", "source": "code (probe check)"},
        {"where": "{}, {}".format(decision["deployment"]["model_provider"], decision["deployment"]["model_processing_location"]),
         "what": "The message text, sent once per check for processing",
         "retention": decision["retention"]["anthropic_processing"] or "Not yet confirmed (Data Protection)",
         "source": "code (backend) + decision.json"},
    ]

    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "release": release,
        "decision": decision["decision"],
        "deployment": decision["deployment"],
        "claims": claims,
        "baseline": {"runs": runs, "skipped": skipped, "min_runs": MIN_BASELINE_RUNS, "changed": changed,
                     "other_runs_in_log": len({json.loads(l)["run_id"] for l in (log_path or HERE / "inbox" / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}) - len(runs) - len(skipped),
                     "latest": latest, "thresholds": thresholds},
        "failures": failures,
        "scope_limits": scope_limits,
        "independence_tests": independence,
        "hosted_checks": hosted,
        "test_suites": suites,
        "logging": logging,
        "data_flow": data_flow,
        "compliance_questions": decision["compliance_questions"],
        "open_decisions": ([{"item": "Retention period for the app's logs", "owner": "Data Protection"}] if decision["retention"]["app_logs"] is None else [])
                          + ([{"item": "Anthropic's retention terms for message text", "owner": "Data Protection"}] if decision["retention"]["anthropic_processing"] is None else [])
                          + [{"item": q["article"] + ": " + q["question"], "owner": "Compliance (with Legal input)"} for q in decision["compliance_questions"] if not q["answer"]],
        "triggers": {k: v for k, v in decision["triggers"].items() if not k.startswith("_")},
        "roles": decision["roles"],
    }


def main():
    facts = build()
    out = HERE / "out" / "facts.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(facts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Keep out/release.json in step with the facts, so the two can never disagree.
    (HERE / "out" / "release.json").write_text(json.dumps(facts["release"], indent=2) + "\n", encoding="utf-8")
    print("release {}  ·  ".format(facts["release"]["release_id"]) +
          "  ".join("{} {}".format(c["id"], c["status"]) for c in facts["claims"]))
    for s in facts["test_suites"]:
        print("  tests: {:<36} {:>3}  {}".format(s["suite"], s["tests"], "passed" if s["passed"] else "FAILED"))


if __name__ == "__main__":
    main()
