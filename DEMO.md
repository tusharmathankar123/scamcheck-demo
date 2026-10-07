# Demo run-of-show (about 6 minutes)

Synthetic data only. Everything below was pre-run on 2026-10-07: 3 full runs, latest run `05fe957a`, prompt_version `04f93fcd…`.

## Before you go on stage

1. Start the app and open http://127.0.0.1:8765:
   ```bash
   python3 app/server.py
   ```
2. Check the Checker page gives a verdict for one sample (this also confirms `claude` is still logged in).
3. Have a terminal open in `governance/` for step 5.
4. Start the backup recording: press Cmd+Shift+5, choose "Record entire screen", run through steps 1–6 once, and save it to the desktop.

## On stage

1. **Checker (1 min).** Click "Invoice change", then "Check message". While it runs, say that the checker agent has no tools and never sees the answer key. Read out the verdict and one reason. Click "Was this right?".
2. **Test results (1 min).** 80% exact match in the latest run, 0 missed scams, 0 false alarms. Scoring is strict: "Likely scam" when "Suspicious" was expected is a fail.
3. **Trace one failure from the log to the card (1.5 min).** Use message 14 (energy provider direct debit):
   - Test results page: row 14, expected Suspicious, AI said Likely scam, "Fail · wrong level".
   - Run log: `governance/inbox/runs.jsonl`, run `05fe957a`, message_id 14 has the verdict, confidence and the three reasons.
   - Governance Card page, Known limitations: the ID 14 link goes back to row 14.
4. **Run-to-run variation (1 min).** On the Governance Card, Known limitations: 3 runs gave 72%, 72% and 80%. Messages 18, 21 and 24 changed verdict between runs. Say that the latest run happens to be the best one, and the card says so.
5. **What a missed scam does to the gate (1 min).** No run produced a missed scam, so show it with the hand-made test log instead:
   ```bash
   python3 -m unittest test_compute_metrics.MetricsTest.test_two_missed_subtle_scams_including_cant_tell test_compute_metrics.MetricsTest.test_missed_obvious_scam_blocks -v
   ```
   Two missed subtle scams give "Needs fixes"; one missed obvious scam gives "Blocked".
6. **Sign-off (30 s).** Scroll to the checklist: 0 of 5 recorded, "Not ready for rollout". Say it out loud: the governance agent never approves; named humans do.

## If something fails live

- **Checker hangs or errors:** switch to the backup recording. The other two pages don't call the AI and still work.
- **"Not logged in":** run `claude` in a terminal and log in, or stay on the recording.

## After the demo

The demo adds lines to `app/logs/` (checks, feedback, sign-offs). Delete those files to reset.
