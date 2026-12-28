"""Keera's Claude Code statusline, given to agents with `claude --settings`.

A statusLine set with --settings replaces the user's own for that session, so this
script chains to it: the user's statusline gets the same stdin and its output is
printed unchanged. In parallel it forwards the plan-limit and context usage to Keera.
Claude Code runs this on every refresh, so it must stay fast and never fail.
Stdlib only: it runs under Keera's interpreter but outside the app.

Usage: python keera_statusline.py <report url> <state dir>
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

AGENT_ID_ENV = "KEERA_AGENT_ID"
MARKER = "keera_statusline"
CHAIN_TIMEOUT = 2.0
REPORT_TIMEOUT = 1.0
ACCEPTED_TTL_SECONDS = 5 * 60
LIMIT_WINDOWS = ("five_hour", "seven_day")


def _get(data, *keys):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def report_body(agent_id: int, payload: dict) -> dict:
    body = {
        "agent_id": agent_id,
        "session_id": _get(payload, "session_id"),
        "model": _get(payload, "model", "id"),
        "context_used_percentage": _get(payload, "context_window", "used_percentage"),
        "context_window_size": _get(payload, "context_window", "context_window_size"),
    }
    for window in LIMIT_WINDOWS:
        body[f"{window}_used_percentage"] = _get(payload, "rate_limits", window, "used_percentage")
        body[f"{window}_resets_at"] = _get(payload, "rate_limits", window, "resets_at")
    return body


def user_statusline_command(cwd: str | None) -> str | None:
    """The statusLine command Claude Code would run without Keera's --settings."""
    candidates = (
        [os.path.join(cwd, ".claude", name) for name in ("settings.local.json", "settings.json")]
        if cwd
        else []
    )
    # Claude runs this script with its own env, so CLAUDE_CONFIG_DIR names the account in use.
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude")
    candidates.append(os.path.expanduser(os.path.join(config_dir, "settings.json")))
    for path in candidates:
        try:
            with open(path) as handle:
                line = _get(json.load(handle), "statusLine")
        except (OSError, ValueError):
            continue
        if not isinstance(line, dict) or line.get("type", "command") != "command":
            continue
        command = line.get("command")
        if isinstance(command, str) and command.strip() and MARKER not in command:
            return command
    return None


def summary(payload: dict) -> str:
    """A compact line for when the user has no statusline of their own."""
    parts = []
    for window, label in zip(LIMIT_WINDOWS, ("5h", "wk")):
        used = _get(payload, "rate_limits", window, "used_percentage")
        if isinstance(used, (int, float)):
            parts.append(f"{label} {used:.0f}%")
    context = _get(payload, "context_window", "used_percentage")
    if isinstance(context, (int, float)):
        parts.append(f"ctx {context:.0f}%")
    return " · ".join(parts)


def _read_text(path: str) -> str | None:
    try:
        with open(path) as handle:
            return handle.read()
    except (OSError, ValueError):
        return None


def _accepted_recently(path: str, body: str) -> bool:
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return False
    return 0 <= age < ACCEPTED_TTL_SECONDS and _read_text(path) == body


def _report(url: str | None, state_dir: str | None, payload: dict) -> None:
    agent_id = os.environ.get(AGENT_ID_ENV, "")
    if not url or not agent_id.isdigit():
        return
    body = json.dumps(report_body(int(agent_id), payload))
    accepted_path = os.path.join(state_dir, f"{agent_id}.json") if state_dir else None
    if accepted_path and _accepted_recently(accepted_path, body):
        return
    request = urllib.request.Request(
        url,
        data=body.encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        urllib.request.urlopen(request, timeout=REPORT_TIMEOUT).close()
        if accepted_path:
            os.makedirs(state_dir, exist_ok=True)
            with open(accepted_path, "w") as handle:
                handle.write(body)
    except Exception:
        pass


def _chain(raw: bytes, payload: dict) -> str:
    cwd = _get(payload, "workspace", "current_dir") or _get(payload, "cwd") or os.getcwd()
    command = user_statusline_command(cwd)
    if not command:
        return ""
    try:
        result = subprocess.run(
            command, shell=True, input=raw, capture_output=True, timeout=CHAIN_TIMEOUT
        )
    except Exception:
        return ""
    return result.stdout.decode(errors="replace")


def main(argv: list[str]) -> None:
    raw = sys.stdin.buffer.read()
    try:
        payload = json.loads(raw or b"{}")
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    url, state_dir = (argv[1:3] + [None, None])[:2]
    reporter = threading.Thread(target=_report, args=(url, state_dir, payload), daemon=True)
    reporter.start()
    output = _chain(raw, payload)
    sys.stdout.write(output if output.strip() else summary(payload))
    sys.stdout.flush()
    reporter.join(REPORT_TIMEOUT)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except BaseException:
        pass
    sys.exit(0)
