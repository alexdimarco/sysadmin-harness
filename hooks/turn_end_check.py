#!/usr/bin/env python3
"""turn_end_check.py: a Claude Code Stop hook for the sysadmin role. Before the agent ends a turn, it reads the
worklog for things the agent left open, and if it finds one it asks the agent (once) to record it first.

  1. An open pre-check: a "Pre-check:" line today that no later "Result:" closed (each Result closes the newest
     pre-check still open). A change still running gets `wl result "partial: ..."`.
  2. A stale "In flight:" item: an "In flight:" note (today or yesterday) older than STALE_MIN minutes with no later
     "Done:" or "In flight:" note sharing a key (any #number, or the same first three words; a worker's leading
     "[tag]" is ignored). Writing a fresh "In flight:" note with the state refreshes it.
  3. Keys not saved:
     a. a key file in the kit's secrets/ folders or ~/.ssh that is in no password-manager zip and not in
        method/keys-left-out.txt (bin/keys-saved.py status --hook);
     b. a zip waiting WAIT_H hours or more for the owner to say it is in their password manager (named at most
        once every WAIT_H hours per zip);
     c. a "Result:" line today that made, replaced or found a key, with no later line naming keys-saved.py or a
        key check (a key made on a server must reach the kit and the password manager too).

Why: rules the agent must remember are not enough. These three were missed in practice, each more than once, so a
machine checks them at the one moment the agent is about to stop.
Acts only in sessions with the sysadmin role (marker $SYSADMIN_KIT/roles/sysadmin/<session>, or SYSADMIN_ROLE=1).
Blocks at most once per stop (stop_hook_active). Fails open: any error means no output and exit 0.
"""
import datetime
import json
import os
import re
import subprocess
import sys

KIT = os.path.expanduser(os.environ.get("SYSADMIN_KIT", "~/sysadmin-kit"))
STALE_MIN = 180
WAIT_H = 12
KEY_EVENT = re.compile(r"\b(new|made|make|replaced?|rotated?|created?|generated?|issued?|found)\b.{0,60}?"
                       r"\b(keys?|tokens?|passwords?|secrets?|passphrases?|certificates?)\b", re.I)
KEY_CHECK = ("keys-saved", "key check")
LINE = re.compile(r"^- (\d{1,2}):(\d{2}) (Pre-check|Result|Note): ?(.*)$")


def key(text):
    """An item's keys: its #numbers and its first three words; two lines are the same item if any key is shared."""
    words = " ".join(re.sub(r"[^\w# ]", " ", text.lower()).split()[:3])
    return set(re.findall(r"#\d+", text)) | {words}


def norm(text):
    """Drops a worker's own tag at the start, like "[backup worker] Done: ..."."""
    return re.sub(r"^\[[^\]]*\]\s*", "", text)


def lines(day):
    path = os.path.join(KIT, "worklog", day.strftime("%Y-%m-%d") + ".md")
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                m = LINE.match(raw.rstrip("\n"))
                if m:
                    t = datetime.datetime.combine(day, datetime.time(int(m.group(1)), int(m.group(2))))
                    out.append((t, m.group(3), m.group(4)))
    except OSError:
        pass
    return out


def main():
    data = json.load(sys.stdin)
    if data.get("stop_hook_active"):
        return
    sid = str(data.get("session_id") or "")
    if not (os.environ.get("SYSADMIN_ROLE") == "1" or (sid and os.path.exists(os.path.join(KIT, "roles", "sysadmin", sid)))):
        return
    now = datetime.datetime.now()
    today = lines(now.date())
    both = lines(now.date() - datetime.timedelta(days=1)) + today
    problems = []

    open_pres = []
    for t0, kind, text in today:
        if kind == "Pre-check":
            open_pres.append((t0, text))
        elif kind == "Result" and open_pres:
            open_pres.pop()
    for t0, text in open_pres[-3:]:
        problems.append(f"open pre-check from {t0:%H:%M} with no `wl result` after it (a change still running gets "
                        f"`wl result \"partial: ...\"`): \"{text[:110]}\"")

    for i, (t0, kind, text) in enumerate(both):
        text = norm(text)
        if kind != "Note" or not text.startswith("In flight:"):
            continue
        k = key(text[len("In flight:"):])
        later = [norm(x) for _, kk, x in both[i + 1:] if kk == "Note"]
        later = [x for x in later if x.startswith("Done:") or x.startswith("In flight:")]
        if any(key(x.split(":", 1)[1]) & k for x in later):
            continue
        age = (now - t0).total_seconds() / 60
        if age >= STALE_MIN:
            problems.append(f"in flight since {t0:%a %H:%M} ({int(age // 60)} h) with no later `Done:` or fresh "
                            f"`In flight:` line: \"{text[:110]}\"")

    problems += key_problems(today)

    if problems:
        reason = ("Sysadmin turn-end check. Before ending the turn, record these in the worklog, or say in your "
                  "answer why they stay open:\n- " + "\n- ".join(problems[:5]))
        print(json.dumps({"decision": "block", "reason": reason}))


REMINDED = os.path.join(KIT, "roles", "sysadmin", ".zip-reminded.json")


def remind_due(z):
    """A waiting zip is named at most once every WAIT_H hours. Without this it blocked every stop while the owner had
    not uploaded yet: more than half of all end-of-turn blocks in practice, which hid the ones that mattered."""
    import time
    try:
        with open(REMINDED, encoding="utf-8") as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    now = time.time()
    if now - float(seen.get(z, 0)) < WAIT_H * 3600:
        return False
    seen[z] = now
    os.makedirs(os.path.dirname(REMINDED), exist_ok=True)
    tmp = REMINDED + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(seen, f)
    os.replace(tmp, REMINDED)
    return True


def key_problems(today):
    out = []
    tool = os.path.join(KIT, "bin", "keys-saved.py")
    if os.path.isfile(tool):
        r = subprocess.run([sys.executable, "-I", tool, "status", "--hook"], capture_output=True, text=True, timeout=30)
        unpacked = [l.split("\t", 1)[1] for l in r.stdout.splitlines() if l.startswith("UNPACKED\t")]
        if unpacked:
            out.append(f"{len(unpacked)} key file(s) are in no password-manager zip: {', '.join(unpacked[:3])}. "
                       "Pack them with what each unlocks (bin/pack-keys.py) and tell the owner, or add them to "
                       "method/keys-left-out.txt with the reason")
        for l in r.stdout.splitlines():
            if l.startswith("WAITING\t"):
                _, z, h = l.split("\t")
                if float(h) >= WAIT_H and remind_due(z):
                    out.append(f"{z} has waited {float(h):.0f} h for the owner's upload: remind them; on their word, "
                               f"`bin/keys-saved.py record <zip>` (next reminder of this zip in {WAIT_H} h)")
    last = None
    for i, (t0, kind, text) in enumerate(today):
        if kind == "Result" and KEY_EVENT.search(text):
            last = (i, t0, text)
    if last and not any(any(k in x for k in KEY_CHECK) for _, _, x in today[last[0]:]):
        out.append(f"the {last[1]:%H:%M} result made, replaced or found a key, and no `keys-saved` or key check line "
                   f"follows it: save the key with its context, or say why it needs no copy: \"{last[2][:90]}\"")
    return out


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
