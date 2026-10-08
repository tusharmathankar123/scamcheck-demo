Checked release: c0456ab0
- C1: Supported — compute_metrics.py's latest run (6242c6e4: 32 exact, 0 missed, 0 false alarms, "Ready for human review") matches baseline.latest, and my own count of all three baseline runs in inbox/runs.jsonl against answer_key.csv gives 32 of 40 exact each time, above the 70% minimum in thresholds.json.
- C2: Cannot verify — the counts match the raw files (0 missed scams in 3 runs; ID 40 was answered "Looks safe" instead of "Can't tell" in each run, giving 3 less-cautious verdicts of 120), but the statement that unreadable replies become ERROR and show as Can't tell rests on an automated test suite I cannot see or re-run.
- C3: Cannot verify — evidence/independence_tests.json does record 4 of 4 passes dated 2026-10-07, but these are manual build-team results (I2 has no automated check) and the automated re-checks are not readable from the files I may use.
- C4: Cannot verify — all 120 baseline verdicts carry a request ID and the same prompt fingerprint and model, but I cannot recompute the release ID or confirm that it changes when the instructions, model, scoring, test set, code or host change.
- C5: Cannot verify — evidence/hosted_checks.json records 6 of 6 passes as stated, but the probe check that no message text is stored, and the "retention not yet set" status, cannot be confirmed from the files I may read.
- C6: Cannot verify — sign-offs are recorded in the live app, which is not among the files I may read; the card itself shows all five roles as Pending.
Issues:
- Commit is shown as "f259b89078e7+uncommitted", so the release was built from code that is not saved in version control; the code fingerprint cannot be matched to a stored commit.
- Section 3 of the card ("Not yet checked") and the Section 5 explanation ("Not yet drafted") are still placeholders; they depend on this check and the limitations draft being added.
- evidence/run_variation.md covers an older prompt version (04f93fcd…, 25 items per run), not the one in this release (e2f2dc8c…); the card does not use it, but it should not be read as evidence for release c0456ab0.
- Section 5 of the card lists the 8 failures from the latest run only. ID 19 also changed between runs and is listed, but it is not a failure in the latest run.
- No sentence in the card was found to claim more than out/facts.json supports; the "Decision requested" wording about approval is the question being put to the people, not a finding.
