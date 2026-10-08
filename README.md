# ScamCheck + Governance Card (demo)

Synthetic data only. "Example Bank" is fictional.

## Run the web app

```bash
python3 app/server.py
```

Open http://127.0.0.1:8765. Pages: Checker (`/`), Test results (`/results`), Governance Card (`/governance`).

To use the Anthropic API instead of the Claude Code CLI (needs `ANTHROPIC_API_KEY` in `.env` and the `.venv`):

```bash
SCAMCHECK_BACKEND=api .venv/bin/python app/server.py
```

**Sign-in and limits.** If `SCAMCHECK_ACCESS_CODE` is set (in `.env` or the environment), every page and API needs
that code first; sign-in lasts 7 days on a device. Checks are limited per device and per day (defaults 20 and 200,
plus 5 seconds between checks), counted per UTC day and rebuilt from the log after a restart. When the server is
reachable beyond this computer (`SCAMCHECK_HOST` other than 127.0.0.1) it refuses to start without an access code.
All settings are listed in `.env.example` and at the top of `app/server.py`.

The app is installable from the browser (Add to Home Screen on iPhone, Install on Android). Phones only allow
installing over HTTPS, so this works once it is hosted. App icons are drawn by `app/make_icons.py`
(`.venv/bin/python app/make_icons.py`).

## Refresh the results and the card

```bash
python3 run_checks.py                                  # Claude Code CLI backend
.venv/bin/python run_checks.py --backend api           # Anthropic API backend (the live one)
```
Runs all 40 test items (25 text messages, 15 emails) through the checker and appends a new run to `governance/inbox/runs.jsonl` (about 5 minutes).

## The Governance Card

The card is built for one **release**: a short ID covering the checker's instructions, model, backend, scoring
code, thresholds, test set, the code that runs checks and controls access, and the host. Any change to those
creates a new release, and every sign-off has to be given again. Styling and documentation don't change it.

Who writes what:

| Part | Written by | File |
|---|---|---|
| The decision requested, retention, questions for Compliance, trigger settings | **People** | `governance/decision.json` |
| Every fact, every claim status, results, data flow, test results | **Code** | `governance/out/facts.json` |
| An independent check of each claim, and the plain-English limitations | **AI** (governance agent) | `governance/out/agent_check.md`, `limitations_draft.md` |
| Sign-offs, bound to the release | **People**, in the app | `app/logs/signoffs.jsonl` |

Rebuild it in the only safe order (facts → draft card → AI check → final card) with one command:

```bash
cd governance && ../.venv/bin/python refresh_card.py
```

The governance agent may only run `python3 compute_metrics.py` and write its two files in `governance/out/`; it
cannot change facts, the card, the decision file or the scripts. The `governance/` folder must be trusted in Claude
Code on this machine, or its permission rules are ignored.

The live app compares its own release ID with the card's. Every page shows a release strip: **Awaiting sign-off**,
**Reviewed**, **Re-review needed** (a live trigger fired: too many 👎 answers or errors in 7 days), **Not reviewed**
(no card for this release; sign-off is closed) or **Approval ended** (after the date in `decision.json`).

## Tests

```bash
cd governance && python3 -m unittest test_compute_metrics -v
.venv/bin/python -m unittest test_run_checks -v        # API backend, offline (from the project folder)
.venv/bin/python -m unittest app.test_server -v        # sign-in, limits, headers (no API calls)
.venv/bin/python -m unittest app.test_logstore -v      # file log store
cd governance && ../.venv/bin/python -m unittest test_build_card -v   # release ID, claims, card
```
`governance/build_facts.py` runs all five suites and puts the results on the card.

## Layout

| Path | What it is |
|---|---|
| `checker/` | Checker agent (`tools: []`) and the 40 test items (texts and emails) without labels |
| `governance/` | Answer key, thresholds, metrics script, run log, evidence, governance agent |
| `governance/decision.json` | The human-owned decision: scope, end date, retention, questions for Compliance, triggers |
| `governance/release.py`, `build_facts.py`, `build_card.py`, `refresh_card.py` | Release ID, facts, card, and the ordered rebuild |
| `render.yaml` | Render Blueprint: one service in Frankfurt with a disk for the logs |
| `run_checks.py` | Plain-code runner between the two agents; writes the audit log |
| `app/` | Local web server and the three pages; `app/logs/` holds live checks, feedback and sign-offs |
| `scam_test_messages.csv` | Original combined test set |
| `claude-code-build-brief.md` | Original build brief |

Scoring: only an exact match passes; "Can't tell" on a scam counts as a missed scam.
