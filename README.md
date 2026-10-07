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
Runs all 25 messages through the checker and appends a new run to `governance/inbox/runs.jsonl` (about 3 minutes).

```bash
cd governance && python3 run_variation.py
```
Compares every complete run of the current prompt and writes `governance/evidence/run_variation.md` for the card.

```bash
cd governance && claude -p --agent governance --strict-mcp-config --setting-sources project "Run your review now and write the Governance Card."
```
Recomputes the metrics and redrafts `governance/out/governance_card.md`. The `governance/` folder must be trusted in Claude Code on this machine, or its permission rules are ignored.

## Tests

```bash
cd governance && python3 -m unittest test_compute_metrics -v
.venv/bin/python -m unittest test_run_checks -v        # API backend, offline (from the project folder)
.venv/bin/python -m unittest app.test_server -v        # sign-in, limits, headers (no API calls)
.venv/bin/python -m unittest app.test_logstore -v      # file log store
```

## Layout

| Path | What it is |
|---|---|
| `checker/` | Checker agent (`tools: []`) and the 25 messages without labels |
| `governance/` | Answer key, thresholds, metrics script, governance agent, run log, evidence, card |
| `governance/run_variation.py` | Compares every complete run of the current prompt; writes `governance/evidence/run_variation.md` |
| `run_checks.py` | Plain-code runner between the two agents; writes the audit log |
| `app/` | Local web server and the three pages; `app/logs/` holds live checks, feedback and sign-offs |
| `scam_test_messages.csv` | Original combined test set |
| `claude-code-build-brief.md` | Original build brief |

Scoring: only an exact match passes; "Can't tell" on a scam counts as a missed scam.
