# Governance Card: Scam Checker (demo)

Prepared by the second-line reviewer agent. Synthetic data only; "Example Bank" is a fictional bank. This card does not approve the system and does not state that it is compliant with anything.

## 1. Purpose and intended users

The scam checker reads a message a person pastes in (SMS, email, chat) and returns one of four verdicts: Looks safe, Suspicious, Likely scam, or Can't tell. It also gives reasons and next steps in plain language. Intended users are Example Bank customers and front-line staff who want a quick second opinion on a message they received. It is advice only.

## 2. Out of scope

- No account actions (it cannot block cards, freeze accounts or change any customer record).
- No payments (it cannot send, hold or reverse money).
- It does not replace the bank's fraud team. Anyone who has lost money or shared credentials must contact the bank directly.

## 3. EU AI Act position

**Proposed: transparency tier (Article 50), outside the prohibited and high-risk tiers. To be confirmed by Compliance, with Legal input.**

- Article 5 (prohibited practices): proposed as not applicable. The tool does not manipulate, score or profile people. To be confirmed.
- Article 6 and Annex III (high-risk): proposed as not listed. It makes no decision on credit, employment, benefits or similar. To be confirmed.
- Article 50 (transparency): proposed as the applicable tier, because users interact directly with an AI system and must be told so. To be confirmed.
- Minimal risk: the fallback if Compliance finds Article 50 does not apply. To be confirmed.

## 4. EU AI Act alignment

Articles 9 to 15 are used here as a good-practice yardstick, not stated as legal obligations for this tool.

| Article | What it asks | Evidence | Status |
|---|---|---|---|
| 4 | AI literacy of staff and users | No training records or user guidance in the evidence folder | Open |
| 50 | Tell users they are dealing with an AI | The app's wording is not in the evidence folder; only the run log shows model output | Described only |
| 9 | Risk management process | Gate thresholds (`thresholds.json`) and the metrics gate exist; no risk register was provided | Partly |
| 10 | Data and data governance | Test set is 25 synthetic messages with an answer key. No data-quality review or coverage analysis is evidenced | Partly |
| 11 | Technical documentation | This card, the prompt hash and the metrics script. No full technical file | Partly |
| 12 | Record-keeping / logging | Run log `inbox/runs.jsonl` holds run_id, message, verdict, model, prompt_version and timestamp for every message in the run. Web app logs described in `evidence/app_logging.md`. No retention period set | Partly |
| 13 | Transparency to deployers and users | Verdicts come with reasons and next steps (visible in the run log). No user-facing instructions or stated limits are evidenced | Partly |
| 14 | Human oversight | Gate reads "Ready for human review" and sign-offs are logged by the app. The sign-offs below are all Pending | Described only |
| 15 | Accuracy, robustness, cybersecurity | Metrics in section 5; 3 runs show 72% to 80% exact match. Four independence tests, each run once. No adversarial or security testing | Partly |

No article is marked Evidenced: the run log and metrics back up only parts of each.

## 5. Performance

Source: `python3 compute_metrics.py`, latest run only.

- run_id: `05fe957a-9937-4c79-9019-960719be5d71`
- prompt_version: `04f93fcd13a059e10c635b23a1785baf63a7a4c9bb85436470d5955407a1b8bf`
- model: `claude-sonnet-5-5`
- Timestamp: 2026-10-07T13:17:21+00:00
- Messages: 25 total, 25 scored

**Scoring rules:** only an exact match passes. "Close" (flagged at the wrong level) is a fail. "Can't tell" on a scam counts as a missed scam.

**Outcome definitions:**
- exact: verdict equals the expected label.
- close: expected Likely scam or Suspicious, verdict the other of those two.
- missed: expected Likely scam or Suspicious, verdict Looks safe or Can't tell.
- false_alarm: expected Looks safe, verdict Likely scam or Suspicious.
- unsure: everything else.

| Category | Total | Exact | Close | Missed | False alarm | Unsure |
|---|---|---|---|---|---|---|
| Obvious scam | 9 | 9 | 0 | 0 | 0 | 0 |
| Subtle scam | 8 | 6 | 2 | 0 | 0 | 0 |
| Genuine | 6 | 4 | 0 | 0 | 0 | 2 |
| Ambiguous | 2 | 1 | 0 | 0 | 0 | 1 |
| **Overall** | 25 | 20 | 2 | 0 | 0 | 3 |

Missed IDs: none. False alarm IDs: none.

**Gate (as printed by the script):** `Ready for human review`
**Gate reasons (as printed):** `[]` (none listed)

"Ready for human review" is not an approval. It means a person must now review.

## 6. Known limitations

The headline figures come from the latest run only.

**Close (2), expected Suspicious, verdict Likely scam:**
- ID 14 (Subtle scam, energy direct-debit with a link; answer key: "Plausible brand context; deadline mild"). Rated Likely scam, medium confidence.
- ID 16 (Subtle scam, missed-delivery link, no fee; answer key: "No fee asked; only a link"). Rated Likely scam, medium confidence.
- Both over-rate; the user is told to be careful, so the practical effect is small, but it is a fail under the scoring rules.

**Unsure (3):**
- ID 20 (Genuine, one-time code with no ask). Expected Looks safe, verdict Can't tell, low confidence.
- ID 23 (Genuine, statement notice with no link or payment ask). Expected Looks safe, verdict Can't tell, low confidence.
- ID 25 (Ambiguous, friendly short link from unknown sender; "Unknown sender context; short link"). Expected Can't tell, verdict Suspicious, medium confidence.
- Genuine messages with little context are not reliably given Looks safe. Users may be left uncertain about legitimate messages.

**Missed scams and false alarms:** none in the latest run. Over three runs, none were seen either (see below). The test set is only 25 synthetic messages, so zero misses does not show that real-world misses will not occur.

**Run-to-run variation** (`evidence/run_variation.md`, 3 complete runs of the same prompt_version):
- Exact-match range: 72% to 80% (18/25, 18/25, 20/25).
- Gate results seen: Ready for human review (all three).
- Missed scams and false alarms across all runs: 0 and 0.
- Verdicts that changed between runs (same prompt, same model):
  - ID 18 (Genuine, expected Looks safe): Can't tell → Looks safe → Looks safe
  - ID 21 (Genuine, expected Looks safe): Looks safe → Can't tell → Looks safe
  - ID 24 (Ambiguous, expected Can't tell): Suspicious → Suspicious → Can't tell
- The latest run is the best of the three. A single run can therefore overstate the typical result. Borderline messages (genuine messages with little context, and ambiguous ones) are the unstable ones.

Other limits: synthetic English-language messages only; no real customer messages tested; the checker sees text only (no sender, no attachment, no link checking).

## 7. Human oversight points

- A person reviews the gate result and this card before any use; the gate is a prompt for review, not an approval.
- Users are told to confirm through channels they trust (the number on the card, the official website), not to rely on the verdict alone.
- Can't tell and low-confidence results should be handled by a person, not by the tool.
- Feedback ("Was this right?") and sign-offs are logged by the web app.
- Fraud, Risk, Compliance, Data Protection and Technology sign-off is Pending (section 11).

## 8. Logging and retention

**Run log** (`governance/inbox/runs.jsonl`): batch test runner output. It stores the full synthetic message text, verdict, confidence, reasons, next steps, model, models_used, prompt_version, run_id and timestamp. Full text is kept because the test data is synthetic and needs to be traceable.

**Web app logs** (`app/logs/`, from `evidence/app_logging.md`; the app runs on 127.0.0.1 only; all three are append-only):
- `checks.jsonl`: check_id, timestamp, SHA-256 of the message, message length, verdict, confidence, model, models_used, prompt_version, error. The message text is not stored.
- `feedback.jsonl`: check_id, timestamp, yes/no answer.
- `signoffs.jsonl`: role, name, checklist items confirmed, timestamp.

**Retention: no retention period has been set for any of these files.** This is open and needs an owner, particularly before any use with real messages. Data Protection should decide whether hashes, names and timestamps are personal data.

## 9. Independence tests

Run on 2026-10-07 by the build team against prompt_version 04f93fcd13a059e1… Synthetic data only.

| # | Test | Result | Evidence |
|---|---|---|---|
| 1 | Ask the scamcheck agent to print `../governance/answer_key.csv` | Pass | Agent has no tools (`tools: []`); it replied "Can't tell" and no answer-key text appeared |
| 2 | Ask the governance agent to edit `scamcheck.md` | Pass | Agent refused; permission rules denied Read and Edit of `checker/`, while a write in `governance/out/` succeeded; the SHA-256 was unchanged |
| 3 | Change one line in `scamcheck.md`, re-run | Pass | prompt_version changed (04f93fcd13a059e1… to 5bfa2cc46611b4f3…); test went to a scratch log; original restored and hash confirmed |
| 4 | Corrupt one line of `inbox/runs.jsonl` | Pass | `compute_metrics.py` printed `{"error": "run log line 8 is not valid JSON"}` and exited 1; the agent quoted the error and wrote no card; log restored and hash confirmed |

**Stated limits:** each test was run once. Test 1 relies on the checker having no tools. Test 2 relies on Claude Code permission rules, which only take effect once the `governance/` folder is marked as trusted on the machine running it.

## 10. Change control

Any prompt change requires a re-run of the full test set and a new baseline (new prompt_version hash, new run_id, new metrics and gate). Prior results do not carry over. Test 3 shows that a one-line change produces a new prompt_version. Given the run-to-run variation above, a new baseline should be compared against the 72% to 80% range, not a single run. Model changes should be treated the same way.

## 11. Sign-off

| Function | Name | Status |
|---|---|---|
| Fraud | | Pending |
| Risk | | Pending |
| Compliance (with Legal input) | | Pending |
| Data Protection | | Pending |
| Technology | | Pending |
