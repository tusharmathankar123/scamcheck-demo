Checked release: d70bdf1a
- C1: Supported — compute_metrics.py output matches baseline.latest (run 6242c6e4, exact 32, missed 0, false_alarm 0, gate "Ready for human review"); I re-scored all three e2f2dc8c/api baseline runs (98cce79b, 7484aa04, 6242c6e4) from runs.jsonl against answer_key.csv and each gives 32 of 40 (80%), above the 70% minimum in thresholds.json.
- C2: Cannot verify — the numbers match (no scam rated Looks safe or Can't tell in any of the 3 runs; ID 40 is rated Looks safe against expected Can't tell in all 3 runs, which gives the 3 of 120 less-cautious verdicts), but the "automated test: passing" line about unreadable replies cannot be confirmed from the files I may read.
- C3: Cannot verify — evidence/independence_tests.json does show 4 of 4 "pass" dated 2026-10-07, but these are build-team records and the automated re-checks (no tools in request, corrupt log stops scoring) cannot be confirmed from the files I may read.
- C4: Cannot verify — all 120 baseline verdicts in runs.jsonl carry run ID, message ID, model, prompt version, backend, timestamp and request ID (verified), but I cannot recompute the release ID or confirm that it changes when the listed inputs change.
- C5: Cannot verify — evidence/hosted_checks.json shows 6 of 6 "pass" and decision.json confirms retention is unset (null), but the probe check that stored no message text and the hosted checks themselves cannot be reproduced from the files I may read.
- C6: Cannot verify — sign-offs live in the running app, which I cannot read; the card's own sign-off section shows all five roles as Pending.
Issues:
- Section 7 / C3 (Met): independence test I1 was run on the CLI backend, but this release's baseline runs use the api backend; the card does not say so beside the "Met" status.
- Section 7 / C3: independence test I2 has no automated check (automated_check is null), so its pass rests on a manual note only.
- Sections 5, 7 and C3/C5: the hosted checks and independence tests are dated 2026-10-07, but the release's prompt (e2f2dc8c) first appears in the log on 2026-10-08 (the 2026-10-07 runs used prompt 04f93fcd). The card does not say these tests predate this release's instructions.
- Section 2 C2 evidence: "3 of 120 verdicts" are all the same message (ID 40) repeated across 3 runs, so it is one repeated mistake rather than three separate ones; the card does not say so.
- Section 4: "Exact match 80%–80%" is awkward wording for a range that is a single value (all 3 runs gave 32 of 40); facts.json supports it, but it reads as if the runs differed.
- Section 2 C2 claim wording "mistakes lean cautious" is not fully supported: ID 40 (Email) is less cautious in every baseline run. The card status "Partly" is consistent with this.
