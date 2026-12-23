#!/usr/bin/env python3
"""role.py: the sysadmin role, switched per session, and its checklist shown every turn.

A Claude Code hook for two events (SessionStart and UserPromptSubmit). It reads the hook's JSON on stdin and prints
text that Claude Code adds to the agent's context.

- A prompt that starts with "sysadmin role on" gives this session the role: a marker file named after the session id
  is made in $SYSADMIN_KIT/roles/sysadmin/.
- A prompt that starts with "sysadmin role off" takes it away: the marker moves to roles/sysadmin/off/.
- While the marker exists (or the environment has SYSADMIN_ROLE=1), every prompt gets $SYSADMIN_KIT/TURN.md, plus
  one line when the security rules are due for their weekly review. Other sessions get nothing from this hook.
- A session that Claude Code copied from one with the role (moved to the background, forked, or resumed under a new
  id) gets the role too, unless it was switched off in that session: see carry_over(). Without this, the role
  silently vanished when a session came back under a new id.
- At every start or resume, one line for the person: either "the role is on" or how to turn it on.

Why: a model does not keep a rule it read once; within a long session the effect fades with every turn. So the
checklist is put in front of it again on every prompt, and only in sessions doing this work.
Fails open: any error prints nothing and exits 0, so a broken hook never blocks a prompt.
"""
import json
import os
import re
import sys
import time

KIT = os.path.expanduser(os.environ.get("SYSADMIN_KIT", "~/sysadmin-kit"))
ROLES = os.path.join(KIT, "roles", "sysadmin")
CHECKLIST = os.path.join(KIT, "TURN.md")
RULES = os.path.join(KIT, "SECURITY-RULES.md")
REVIEW_DAYS = 7


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    sid = str(data.get("session_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", sid):
        return
    marker = os.path.join(ROLES, sid)
    prompt = str(data.get("prompt") or "")
    m = re.match(r"\s*sysadmin role (on|off)\b", prompt, re.I)
    carried = ""
    if not m and not os.path.exists(marker):
        try:
            carried = carry_over(sid, data.get("transcript_path"), data.get("source") or "a prompt")
        except Exception:
            carried = ""
    role_on = os.path.exists(marker) or os.environ.get("SYSADMIN_ROLE") == "1"
    if data.get("hook_event_name") == "SessionStart":
        try:
            record_shell(sid, data.get("source"))
        except OSError:
            pass
        session_start(role_on, carried)
        return
    note = carried
    if m and m.group(1).lower() == "on":
        os.makedirs(ROLES, exist_ok=True)
        with open(marker, "a") as f:
            f.write("on %s cwd %s\n" % (time.strftime("%Y-%m-%d %H:%M %Z"), data.get("cwd", "")))
        note = "Sysadmin role switched ON for this session by the owner's prompt.\n"
        role_on = True
    elif m:
        off = os.path.join(ROLES, "off")
        os.makedirs(off, exist_ok=True)
        if os.path.exists(marker):
            with open(marker, "a") as f:
                f.write("off %s\n" % time.strftime("%Y-%m-%d %H:%M %Z"))
            os.replace(marker, os.path.join(off, sid))
        else:  # no role here yet: still recorded, so the role is not carried over into this session later
            with open(os.path.join(off, sid), "a") as f:
                f.write("off %s (switched off before any role; no carry-over)\n" % time.strftime("%Y-%m-%d %H:%M %Z"))
        print("Sysadmin role switched OFF for this session by the owner's prompt; the checklist stops from the next prompt.")
        return
    if not role_on:
        return
    try:
        with open(CHECKLIST, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = "Sysadmin role is on, but %s is missing: tell the owner.\n" % CHECKLIST
    sys.stdout.write(note + text + review_due())


# Role carry-over. Claude Code can copy a session under a new id: moved to the background, forked, or resumed. The
# copy's transcript names where it came from in one top-level line near its start (and again after a resume):
# {"type":"derived-from","sessionId":<this id>,"sessions":[{"id":<parent id>,"via":"compact"|"fork"|...}]}.
# A copy of a session that has the role gets it too, unless the role was switched off in the copy itself.
DERIVED_HEAD = 256 * 1024
DERIVED_TAIL = 256 * 1024


def role_parent(sid, transcript):
    """(parent id, how it was copied) when this session's transcript says it came from a session that has the role
    now; else None. Only Claude Code's own top-level "derived-from" line counts, for this session id."""
    path = str(transcript or "")
    if not path.endswith(".jsonl") or not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        head = f.read(DERIVED_HEAD)
        size = os.fstat(f.fileno()).st_size
        tail = b""
        if size > DERIVED_HEAD:
            f.seek(max(DERIVED_HEAD, size - DERIVED_TAIL))
            tail = f.read(DERIVED_TAIL)
    for raw in (head + b"\n" + tail).splitlines():
        if b"derived-from" not in raw:
            continue
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict) or o.get("type") != "derived-from" or o.get("sessionId") != sid:
            continue
        for s in o.get("sessions") or []:
            if not isinstance(s, dict):
                continue
            pid = str(s.get("id") or "")
            if pid != sid and re.fullmatch(r"[A-Za-z0-9_-]{8,80}", pid) and os.path.isfile(os.path.join(ROLES, pid)):
                return pid, str(s.get("via") or "")
    return None


def carry_over(sid, transcript, when):
    """Give this session the role when it is a copy of a session that has it. Returns a note for the turn, or ""."""
    if os.path.exists(os.path.join(ROLES, "off", sid)):
        return ""
    found = role_parent(sid, transcript)
    if not found:
        return ""
    pid, via = found
    os.makedirs(ROLES, exist_ok=True)
    with open(os.path.join(ROLES, sid), "a") as f:
        f.write("on %s carried over from %s (via %s, at %s)\n" % (time.strftime("%Y-%m-%d %H:%M %Z"), pid,
                                                                  via or "?", when or "?"))
    return ("Sysadmin role carried over: this session was copied from session %s (via %s), which has the role. "
            "Type \"sysadmin role off\" to stop it.\n" % (pid, via or "unknown"))


def record_shell(sid, source):
    """Keep the shell this session's commands run in, as Claude Code chose it at start-up: CLAUDE_CODE_SHELL, else
    SHELL. A session keeps its start-up shell when settings change later, while its environment (and so the hooks')
    takes the new value: seen when a machine
    moved to bash and a running session stayed on zsh. The shell
    guard reads roles/shells/<session> instead of its own environment. Not on compaction or /clear (same process)."""
    if source not in (None, "", "startup", "resume"):
        return
    d = os.path.join(KIT, "roles", "shells")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, sid), "w") as f:
        f.write((os.environ.get("CLAUDE_CODE_SHELL") or os.environ.get("SHELL", "")) + "\n")


def session_start(role_on, carried=""):
    if role_on:
        msg = "Sysadmin role is ON for this session (type \"sysadmin role off\" to stop the checklist)."
        ctx = "This session has the sysadmin role: the sysadmin checklist and rules apply."
        if carried:
            msg = "Sysadmin role is ON: carried over from the session this one was copied from (type \"sysadmin role off\" to stop it)."
            ctx += "\n" + carried
    else:
        msg = "Using this session for sysadmin work? Type: sysadmin role on"
        ctx = ("This session does not have the sysadmin role. If the owner asks for sysadmin work (servers, machines, "
               "networks, the kit folder), remind them once to type \"sysadmin role on\" first.")
    sys.stdout.write(json.dumps({"systemMessage": msg,
                                 "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ctx}}))


def review_due():
    """One extra line when SECURITY-RULES.md's "Last reviewed:" date is REVIEW_DAYS or more days old."""
    try:
        with open(RULES, encoding="utf-8") as f:
            m = re.search(r"^Last reviewed: (\d{4}-\d{2}-\d{2})", f.read(), re.M)
    except OSError:
        return ""
    if not m:
        return "- **Security rules:** SECURITY-RULES.md has no 'Last reviewed: YYYY-MM-DD' date: tell the owner.\n"
    days = int((time.time() - time.mktime(time.strptime(m.group(1), "%Y-%m-%d"))) // 86400)
    if days < REVIEW_DAYS:
        return ""
    return ("- **Security rules review due:** last reviewed %s, %d days ago. Go through SECURITY-RULES.md with the "
            "owner this week, then update its 'Last reviewed:' line.\n" % (m.group(1), days))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
