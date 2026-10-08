#!/usr/bin/env python3
"""Renders the Governance Card from out/facts.json. Every section states where its content comes from:
code (facts.json), people (decision.json) or AI (the governance agent's checks, added in F4).

Run after build_facts.py:  ../.venv/bin/python build_facts.py && ../.venv/bin/python build_card.py
Writes out/governance_card.md. Synthetic data only.
"""
import json
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATUS = {"pass": "✅ Met", "partial": "⚠️ Partly", "fail": "❌ Not met", "open": "⬜ Needs people"}
OUTCOME = {"close": "wrong level", "unsure": "unsure", "missed": "MISSED SCAM", "false_alarm": "FALSE ALARM", "error": "error"}


def pct(n, d):
    return "{:.0%}".format(n / d) if d else "n/a"


def long_date(iso):
    d = date.fromisoformat(iso)
    return "{} {} {}".format(d.day, d.strftime("%B"), d.year)


def source(text):
    return "_Source: {}_".format(text)


def agent_file(name, release_id, folder=None):
    """The governance agent's output, only if it was written for this exact release; otherwise None."""
    path = (folder or HERE / "out") / name
    if not path.exists():
        return None
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    if not lines or lines[0].strip() != "Checked release: {}".format(release_id):
        return None
    return "\n".join(lines[1:]).strip()


def render(f, agent_folder=None, draft=False):
    """draft=True leaves out the agent's sections, so the agent checks only what code built."""
    rel, dec, base = f["release"], f["decision"], f["baseline"]
    check = None if draft else agent_file("agent_check.md", rel["release_id"], agent_folder)
    explain = None if draft else agent_file("limitations_draft.md", rel["release_id"], agent_folder)
    latest, runs = base["latest"], base["runs"]
    L = []
    add = L.append

    add("# Governance Card")
    add("")
    add("**Release `{}`** · commit `{}` · generated {}".format(
        rel["release_id"], rel["commit"], f["generated"].replace("T", " ").replace("+00:00", " UTC")))
    add("")
    add("Status: **awaiting human sign-off**. The app shows the live sign-offs and re-review triggers for this release. "
        "Any change to the instructions, model, scoring, test set, code or host creates a new release and resets the sign-offs.")

    add("")
    add("## 1. Decision requested")
    add(source("people — governance/decision.json, drafted by {}, owned by {}".format(dec["drafted_by"], dec["owner"])))
    add("")
    add("- **Decision:** {}".format(dec["statement"]))
    add("- **Audience:** {}".format(dec["audience"]))
    add("- **Data:** {}".format(dec["data"]))
    add("- **Limits:** {}".format(dec["limits"]))
    add("- **Valid until:** {}".format(long_date(dec["valid_until"])))
    add("- **After that:** {}".format(dec["after_expiry"]))

    add("")
    add("## 2. Summary: six claims")
    add(source("code — computed from the run log, settings, evidence files and automated tests"))
    add("")
    add("| # | Claim | Status | Proven by | Owner |")
    add("|---|---|---|---|---|")
    for c in f["claims"]:
        add("| {} | {} | {} | {} | {} |".format(c["id"], c["claim"], STATUS[c["status"]], c["proven_by"], c["owner"]))
    add("")
    for c in f["claims"]:
        add("**{} evidence:**".format(c["id"]))
        for e in c["evidence"]:
            add("- {}".format(e))
        add("")

    add("## 3. Independent check by the governance agent")
    add(source("AI — the governance agent checked each claim against the raw files; it cannot change a fact or a status"))
    add("")
    add(check if check else "Not yet checked for release `{}`.".format(rel["release_id"]))
    add("")

    add("## 4. Results on the test set")
    add(source("code — inbox/runs.jsonl, scored by compute_metrics.py"))
    add("")
    if latest:
        o = latest["overall"]
        add("Scoring is strict: only an exact match passes; a scam rated “Can’t tell” counts as missed. "
            "Latest run `{}` ({}, {}): **{} of {} exact ({})**, {} missed scams, {} false alarms. Gate: **{}**.".format(
                latest["run_id"][:8], latest["backend"], latest["model"], o["exact"], latest["scored"],
                pct(o["exact"], latest["scored"]), o["missed"], o["false_alarm"], latest["gate"]))
        add("")
        add("| Category | Total | Exact | Wrong level | Missed | False alarm | Unsure |")
        add("|---|---|---|---|---|---|---|")
        for cat, b in latest["by_category"].items():
            add("| {} | {} | {} | {} | {} | {} | {} |".format(cat, b["total"], b["exact"], b["close"], b["missed"], b["false_alarm"], b["unsure"]))
        add("")
        if latest.get("by_channel"):
            add("The same run by channel. The gate applies to every item, whatever its channel.")
            add("")
            add("| Channel | Total | Exact | Wrong level | Missed | False alarm | Unsure | Errors |")
            add("|---|---|---|---|---|---|---|---|")
            for ch, b in latest["by_channel"].items():
                add("| {} | {} | {} ({}) | {} | {} | {} | {} | {} |".format(
                    ch, b["total"], b["exact"], pct(b["exact"], b["total"] - b["error"]), b["close"], b["missed"],
                    b["false_alarm"], b["unsure"], b["error"]))
            add("")
    other = base.get("other_runs_in_log", 0)
    add("Every baseline run for this release (minimum {}){}:".format(base["min_runs"],
        "; {} earlier run(s) in the log used a different backend, prompt or model and are not counted".format(other) if other else ""))
    add("")
    add("| Run | Started (UTC) | Exact | Missed | False alarms | Gate |")
    add("|---|---|---|---|---|---|")
    for r in runs:
        add("| `{}` | {} | {} of {} ({}) | {} | {} | {} |".format(
            r["run_id"][:8], r["timestamp"].replace("T", " ").replace("+00:00", ""), r["exact"], r["scored"],
            pct(r["exact"], r["scored"]), r["missed"], r["false_alarm"], r["gate"]))
    if not runs:
        add("| — | — | — | — | — | No complete runs yet |")

    add("")
    add("## 5. Known limitations")
    add(source("code for the facts; the explanation after them is AI-drafted, for a person to edit"))
    add("")
    if f["failures"]:
        for x in f["failures"]:
            add("- ID {} ({}{}): expected {}, AI said {} — {}{}. Why it’s hard: {}.".format(
                x["id"], x["category"], ", email" if x.get("channel") == "Email" else "", x["expected"], x["verdict"],
                OUTCOME.get(x["outcome"], x["outcome"]), ", " + x["direction"] if x.get("direction") else "",
                x["why_hard"].rstrip(".")))
    else:
        add("- Every message got its expected verdict in the latest run.")
    for ch in base["changed"]:
        add("- ID {} changed verdict between runs: {}.".format(ch["id"], " → ".join(ch["verdicts"])))
    for s in f.get("scope_limits", []):
        add("- {} (Source: {})".format(s["text"], s["source"]))
    add("")
    add("**Explanation (AI-drafted, not yet edited by a person):**")
    add("")
    add(explain if explain else "Not yet drafted for release `{}`.".format(rel["release_id"]))

    add("")
    add("## 6. Where data goes")
    add(source("code (a probe check sent through the real server code) and decision.json"))
    add("")
    add("| Where | What | Kept for | Known from |")
    add("|---|---|---|---|")
    for d in f["data_flow"]:
        add("| {} | {} | {} | {} |".format(d["where"], d["what"], d["retention"], d["source"]))

    add("")
    add("## 7. Controls and tests")
    add(source("evidence/hosted_checks.json and evidence/independence_tests.json (recorded by the build team); automated suites re-run by code"))
    add("")
    add("| Check | Result | Date |")
    add("|---|---|---|")
    for c in f["hosted_checks"]["checks"]:
        add("| {}{} | {} | {} |".format(c["check"], ". Note: {}".format(c["note"]) if c.get("note") else "", c["result"], c["date"]))
    for t in f["independence_tests"]:
        add("| Independence {}: {} | {} | {} |".format(t["id"], t["test"], t["result"], t["date"]))
    add("")
    add("| Automated suite | Tests | Result |")
    add("|---|---|---|")
    for s in f["test_suites"]:
        add("| {} | {} | {} |".format(s["suite"], s["tests"], "passed" if s["passed"] else "**FAILED**"))

    add("")
    add("## 8. Questions for Compliance (EU AI Act)")
    add(source("people — answers to be given by Compliance with Legal input; this card does not classify the system"))
    add("")
    add("| Article | Question | Evidence to draw on | Answer |")
    add("|---|---|---|---|")
    for q in f["compliance_questions"]:
        add("| {} | {} | {} | {} |".format(q["article"], q["question"], q["evidence"], q["answer"] or "Open"))

    add("")
    add("## 9. Open decisions")
    add(source("code — every human-owned field in decision.json that is still empty"))
    add("")
    for d in f["open_decisions"]:
        add("- {} — **{}**".format(d["item"], d["owner"]))

    add("")
    add("## 10. Re-review triggers")
    add(source("decision.json; checked live by the app"))
    add("")
    t = f["triggers"]
    add("- Any change to release `{}` (instructions, model, scoring, test set, code or host): a new release, with all sign-offs reset.".format(rel["release_id"]))
    add("- More than {:.0%} of “Was this right?” answers are 👎 over {} days, once there are at least {} answers.".format(
        t["thumbs_down_rate_over"], t["window_days"], t["thumbs_down_min_answers"]))
    add("- More than {:.0%} of live checks end in an error over {} days, once there are at least {} checks.".format(
        t["error_rate_over"], t["window_days"], t["error_min_checks"]))
    add("- The approval ends on {}.".format(long_date(dec["valid_until"])))
    add("")
    add("A trigger marks the card “Re-review needed”; it never switches the app off. A 👎 is an opinion, not proof the AI was wrong.")

    add("")
    add("## 11. Sign-off")
    add(source("people — recorded in the app against release `{}`".format(rel["release_id"])))
    add("")
    for role in f["roles"]:
        add("- {}: Pending".format(role))
    return "\n".join(L) + "\n"


def main():
    import sys
    draft = "--draft" in sys.argv
    facts = json.loads((HERE / "out" / "facts.json").read_text(encoding="utf-8"))
    out = HERE / "out" / "governance_card.md"
    out.write_text(render(facts, draft=draft), encoding="utf-8")
    if draft:
        print("draft (no AI sections):", end=" ")
    print("wrote", out.relative_to(HERE.parent), "for release", facts["release"]["release_id"])


if __name__ == "__main__":
    main()
