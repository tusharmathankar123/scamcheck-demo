#!/usr/bin/env python3
"""Plain-code runner: sends each synthetic message to the scamcheck checker and
appends one log line per message to governance/inbox/runs.jsonl.

Two backends, same instructions (checker/.claude/agents/scamcheck.md), same model, no tools:
- cli: `claude -p --agent scamcheck` (needs a logged-in Claude Code CLI)
- api: the Anthropic Messages API (needs ANTHROPIC_API_KEY; run with .venv/bin/python)

This script never reads governance/answer_key.csv. It only appends to the log.
Synthetic data only.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHECKER_DIR = ROOT / "checker"
AGENT_FILE = CHECKER_DIR / ".claude" / "agents" / "scamcheck.md"
MESSAGES_FILE = CHECKER_DIR / "messages.csv"
LOG_FILE = ROOT / "governance" / "inbox" / "runs.jsonl"

VERDICTS = {"Likely scam", "Suspicious", "Looks safe", "Can't tell"}
CONFIDENCES = {"low", "medium", "high"}
TIMEOUT_SECONDS = 180
BACKENDS = ("cli", "api")
# `model: sonnet` in scamcheck.md resolves to this model in Claude Code (as the
# CLI runs log); the API backend names it explicitly so both backends match.
API_MODEL = "claude-sonnet-5-5"
API_TIMEOUT_SECONDS = 60
# US$ per million tokens (input, output), for the cost logged with each API check.
# Output includes the model's hidden thinking tokens. Update when prices change.
API_PRICES_PER_MTOK = {"claude-sonnet-5-5": (2.00, 10.00)}
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": sorted(VERDICTS)},
        "confidence": {"type": "string", "enum": sorted(CONFIDENCES)},
        "reasons": {"type": "array", "items": {"type": "string"}},
        "next_steps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verdict", "confidence", "reasons", "next_steps"],
    "additionalProperties": False,
}


def default_backend():
    backend = os.environ.get("SCAMCHECK_BACKEND", "cli")
    if backend not in BACKENDS:
        sys.exit(f"SCAMCHECK_BACKEND must be one of {BACKENDS}, not {backend!r}")
    return backend


def load_dotenv():
    """Read KEY=value lines from ROOT/.env into the environment if not already set."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def agent_instructions():
    """The body of scamcheck.md (everything after the YAML front matter)."""
    text = AGENT_FILE.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if not text.startswith("---") or len(parts) < 3:
        raise RuntimeError("scamcheck.md has no front matter")
    return parts[2].strip()


def find_claude():
    path = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    if not os.path.exists(path):
        sys.exit("claude CLI not found. Install it and log in first.")
    return path


def prompt_version():
    return hashlib.sha256(AGENT_FILE.read_bytes()).hexdigest()


def parse_verdict(text):
    """Return the verdict dict, or raise ValueError saying what is wrong."""
    text = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"reply is not JSON: {e}")
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    if data.get("verdict") not in VERDICTS:
        raise ValueError(f"bad verdict: {data.get('verdict')!r}")
    if data.get("confidence") not in CONFIDENCES:
        raise ValueError(f"bad confidence: {data.get('confidence')!r}")
    reasons = data.get("reasons")
    if not (isinstance(reasons, list) and len(reasons) == 3 and all(isinstance(r, str) for r in reasons)):
        raise ValueError("reasons must be exactly 3 strings")
    steps = data.get("next_steps")
    if not (isinstance(steps, list) and steps and all(isinstance(s, str) for s in steps)):
        raise ValueError("next_steps must be a non-empty list of strings")
    return {k: data[k] for k in ("verdict", "confidence", "reasons", "next_steps")}


def empty_result(backend):
    return {"verdict": "ERROR", "confidence": None, "reasons": [], "next_steps": [],
            "model": None, "models_used": [], "backend": backend, "endpoint": None, "request_id": None, "usage": None, "error": None}


def api_usage(response):
    """Token counts and estimated cost of one API reply, or None if the reply has no usage."""
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    tokens = {k: getattr(usage, k, None) or 0 for k in
              ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
    price = API_PRICES_PER_MTOK.get(response.model)
    if price:
        # Cache writes bill at 1.25x input and cache reads at 0.1x; the checker doesn't cache, so these are usually 0.
        inputs = (tokens["input_tokens"] + 1.25 * tokens["cache_creation_input_tokens"]
                  + 0.1 * tokens["cache_read_input_tokens"])
        tokens["cost_usd"] = round((inputs * price[0] + tokens["output_tokens"] * price[1]) / 1e6, 6)
    else:
        tokens["cost_usd"] = None
    return tokens


def check_message(text, backend=None, claude=None, client=None):
    """Check one message with the chosen backend. Never retries.

    Returns a dict with verdict, confidence, reasons, next_steps, model,
    models_used, backend, request_id and error. On any failure verdict is
    "ERROR" and error says why.
    """
    backend = backend or default_backend()
    if backend == "api":
        return check_message_api(text, client)
    return check_message_cli(text, claude)


_api_client = None


def api_client():
    global _api_client
    if _api_client is None:
        try:
            import anthropic
        except ImportError:
            sys.exit("The api backend needs the anthropic package: run with .venv/bin/python")
        load_dotenv()
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("ANTHROPIC_API_KEY is not set (put it in .env in the project folder)")
        _api_client = anthropic.Anthropic(timeout=API_TIMEOUT_SECONDS, max_retries=0)
    return _api_client


def check_message_api(text, client=None):
    """One Anthropic Messages API call with the checker's instructions and no tools."""
    import anthropic

    out = empty_result("api")
    client = client or api_client()
    out["endpoint"] = str(getattr(client, "base_url", "")) or None
    try:
        response = client.messages.create(
            model=API_MODEL,
            max_tokens=16000,
            system=agent_instructions(),
            messages=[{"role": "user", "content": f"<message>\n{text}\n</message>"}],
            output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
        )
    except anthropic.AuthenticationError:
        out["error"] = "API key rejected"
        return out
    except anthropic.PermissionDeniedError:
        out["error"] = "access denied for this API key"
        return out
    except anthropic.RateLimitError:
        out["error"] = "API rate limit reached"
        return out
    except anthropic.APIStatusError as e:
        out["error"] = f"API error {e.status_code}: {str(e.message)[:200]}"
        return out
    except anthropic.APIConnectionError:
        out["error"] = "could not reach the API (network error or timeout)"
        return out

    out["model"] = response.model
    out["models_used"] = [response.model]
    out["request_id"] = getattr(response, "_request_id", None)
    out["usage"] = api_usage(response)  # billed even when the reply is then rejected
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        out["error"] = f"model declined (category: {getattr(details, 'category', None)})"
        return out
    if response.stop_reason != "end_turn":
        out["error"] = f"reply did not finish (stop_reason={response.stop_reason})"
        return out
    reply = "".join(b.text for b in response.content if b.type == "text")
    try:
        out.update(parse_verdict(reply))
    except ValueError as e:
        out["error"] = f"{e}; raw reply: {reply[:300]}"
    return out


def check_message_cli(text, claude=None):
    claude = claude or find_claude()
    cmd = [
        claude, "-p",
        "--agent", "scamcheck",
        "--output-format", "json",
        "--strict-mcp-config",           # no MCP servers (mail, drive, etc.)
        "--setting-sources", "project",  # ignore user-level settings
        f"<message>\n{text}\n</message>",
    ]
    out = empty_result("cli")
    try:
        proc = subprocess.run(cmd, cwd=CHECKER_DIR, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        out["error"] = f"timed out after {TIMEOUT_SECONDS}s"
        return out
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError:
        out["error"] = f"CLI output is not JSON (exit {proc.returncode}): {(proc.stdout or proc.stderr)[:300]}"
        return out
    # The verdict comes from the model with the most output tokens; Claude Code
    # can also make small helper calls with another model, listed separately.
    usage = envelope.get("modelUsage") or {}
    if usage:
        out["model"] = max(usage, key=lambda m: usage[m].get("outputTokens", 0))
    out["models_used"] = sorted(usage)
    if usage or envelope.get("total_cost_usd") is not None:
        out["usage"] = {
            "input_tokens": sum(u.get("inputTokens", 0) for u in usage.values()),
            "output_tokens": sum(u.get("outputTokens", 0) for u in usage.values()),
            "cache_creation_input_tokens": sum(u.get("cacheCreationInputTokens", 0) for u in usage.values()),
            "cache_read_input_tokens": sum(u.get("cacheReadInputTokens", 0) for u in usage.values()),
            "cost_usd": envelope.get("total_cost_usd"),  # Claude Code's own estimate
        }
    if envelope.get("is_error") or envelope.get("terminal_reason") != "completed":
        out["error"] = (f"run did not complete (terminal_reason={envelope.get('terminal_reason')}): "
                        f"{str(envelope.get('result'))[:300]}")
        return out
    try:
        out.update(parse_verdict(str(envelope.get("result", ""))))
    except ValueError as e:
        out["error"] = f"{e}; raw reply: {str(envelope.get('result'))[:300]}"
    return out


def main():
    parser = argparse.ArgumentParser(description="Run the scamcheck agent over checker/messages.csv.")
    parser.add_argument("--log", type=Path, default=LOG_FILE,
                        help="log to append to (default: governance/inbox/runs.jsonl)")
    parser.add_argument("--ids", type=lambda s: {int(x) for x in s.split(",")},
                        help="only these message ids, e.g. 1,10 (for tests; use a separate --log)")
    parser.add_argument("--backend", choices=BACKENDS, default=None,
                        help="cli (Claude Code) or api (Anthropic API); default: $SCAMCHECK_BACKEND or cli")
    args = parser.parse_args()
    backend = args.backend or default_backend()
    log_file = args.log.resolve()
    if args.ids and log_file == LOG_FILE:
        sys.exit("A partial run would become the latest run in the real log. Use --log with --ids.")

    claude = find_claude() if backend == "cli" else None
    client = api_client() if backend == "api" else None
    version = prompt_version()
    run_id = str(uuid.uuid4())
    messages = list(csv.DictReader(MESSAGES_FILE.open(encoding="utf-8", newline="")))
    if args.ids:
        messages = [m for m in messages if int(m["id"]) in args.ids]
    log_file.parent.mkdir(parents=True, exist_ok=True)

    print(f"run_id {run_id}\nbackend {backend}\nprompt_version {version}\n{len(messages)} messages", flush=True)
    errors = 0
    costs = []
    for row in messages:
        result = check_message(row["message"], backend, claude, client)
        line = {
            "run_id": run_id,
            "message_id": int(row["id"]),
            "message_text": row["message"],
            "verdict": result["verdict"],
            "confidence": result["confidence"],
            "reasons": result["reasons"],
            "next_steps": result["next_steps"],
            "model": result["model"],
            "models_used": result["models_used"],
            "backend": backend,
            "endpoint": result["endpoint"],
            "request_id": result["request_id"],
            "usage": result["usage"],
            "prompt_version": version,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if result["error"]:
            line["error"] = result["error"]
            errors += 1
        if result["usage"] and result["usage"].get("cost_usd") is not None:
            costs.append(result["usage"]["cost_usd"])
        with log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        print(f"  {row['id']:>2}  {result['verdict']}" + (f"  ({result['error'][:80]})" if result["error"] else ""), flush=True)

    print(f"done: {len(messages) - errors} ok, {errors} ERROR. Log: {log_file}")
    if costs:
        print(f"estimated cost: ${sum(costs):.4f} for {len(costs)} checks (${sum(costs) / len(costs):.4f} each)")


if __name__ == "__main__":
    main()
