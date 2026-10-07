# What the demo web app logs

The demo web app (`app/server.py`) runs only on the local machine (127.0.0.1). It writes three append-only files in `app/logs/`:

- `checks.jsonl`: one line per live check on the Checker page. Fields: check_id, timestamp, device (a random ID created at sign-in; not linked to a person), SHA-256 of the message text, message length, verdict, confidence, model (the one that wrote the verdict), models_used (including any helper model Claude Code called), prompt_version, error (if any). The message text itself is NOT stored.
- `feedback.jsonl`: one line per "Was this right?" click. Fields: check_id, timestamp, answer (yes or no).
- `signoffs.jsonl`: one line per sign-off on the Governance Card page. Fields: role, name, checklist items confirmed, timestamp.

The batch test runner (`run_checks.py`) logs the full synthetic message text to `governance/inbox/runs.jsonl`, because the test set is synthetic and the text is needed to trace results.

No retention period has been set for any of these files.

Access control: when an access code is set, every page and API requires sign-in with that shared code. Sign-in sets a signed, HttpOnly, SameSite=Strict cookie (Secure when hosted) that lasts 7 days and holds only the random device ID and the time it was issued. Wrong codes are limited to 5 per address per 15 minutes. Checks are capped per device and per day (defaults 20 and 200) and counted from `checks.jsonl`. Failed sign-in attempts are not logged to a file.
