#!/usr/bin/env python3
"""command_log.py: records every Bash command a Claude Code session runs, one JSON line per command, in
$SYSADMIN_KIT/logs/commands/YYYY-MM-DD.jsonl (local date; file 0600, folder 0700).

Called by Claude Code hooks (PostToolUse and PostToolUseFailure, matcher Bash).
It stores the command text, never its output (output can hold secrets); only output sizes.
Why: the worklog says why something was done; this record says exactly what ran and when, without depending on
the agent's memory or honesty.
It never fails the hook: any error is swallowed and the command goes on as usual.
Way back: remove the two hook entries from settings.json, then move this file aside.
"""
import datetime
import json
import os
import sys

KIT = os.path.expanduser(os.environ.get("SYSADMIN_KIT", "~/sysadmin-kit"))

try:
    d = json.loads(sys.stdin.read(), strict=False)
    ti = d.get("tool_input") or {}
    tr = d.get("tool_response")
    out = {}
    if isinstance(tr, dict):
        out = {"stdout_chars": len(str(tr.get("stdout", ""))), "stderr_chars": len(str(tr.get("stderr", ""))),
               "interrupted": bool(tr.get("interrupted", False))}
    now = datetime.datetime.now().astimezone()
    failed = d.get("hook_event_name") == "PostToolUseFailure"
    rec = {
        "time": now.isoformat(timespec="seconds"),
        "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "event": d.get("hook_event_name", ""),
        "outcome": "failed" if failed else "ok",
        "session": d.get("session_id", ""),
        "cwd": d.get("cwd", ""),
        "description": ti.get("description", ""),
        "unsandboxed": bool(ti.get("dangerouslyDisableSandbox", False)),
        "background": bool(ti.get("run_in_background", False)),
        "command": ti.get("command", ""),
        **out,
    }
    if failed:
        rec["error"] = str(d.get("error", ""))[:300]
    folder = os.path.join(KIT, "logs", "commands")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    path = os.path.join(folder, now.strftime("%Y-%m-%d") + ".jsonl")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
except Exception:
    pass
sys.exit(0)
