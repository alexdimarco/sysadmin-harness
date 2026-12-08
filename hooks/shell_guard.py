#!/usr/bin/env python3
"""shell_guard.py: a Claude Code PreToolUse hook (Bash, Write, Edit). Warns the agent before a command or script that
uses a pattern that went wrong in practice. It never blocks: it only adds a warning the agent sees.

It detects where it runs: the system (macOS or Linux) and the shell that runs the agent's commands
(CLAUDE_CODE_SHELL when set, else SHELL; for bash, the version is asked of the binary itself).

  1. zsh: an unquoted `$var` is not split into words in `for x in $var`.
  2. zsh: `path` (and fpath, cdpath, manpath) is tied to PATH; using it as a variable breaks every later command.
  3. bash older than 4 (macOS's /bin/bash 3.2): bash 4+ syntax and `**` globs in the commands; and bash 4+ syntax in
     any .sh file written, since scripts move between machines.
  4. Commands that fail on this system: on macOS `timeout`, `sed -i` without a suffix, `date -d`, `stat -c`; on
     Linux `sed -i ''`, `date -v`/`-j`, `stat -f`, macOS-only tools. Only the part that runs here is checked: not
     heredocs, and nothing after `ssh`.
  5. Reading a file or setting that can hold secrets (a read command followed by a .env, config.php, secrets/ or key
     path; whole-object config dumps; docker inspect without --format; bare printenv). Names only, counts and one
     named field are not warned. Filters that missed a format printed secrets into a session four times.
  6. In sysadmin-role sessions: a change-shaped command (push, merge, restart, docker run/pull, package install,
     firewall load, reboot...) while today's worklog has no open pre-check. Skipped when the command calls wl.

Known limits: text in double quotes is read, so a note that only mentions a pattern can be warned about; a quoted
sentence that starts with a command (echo 'git push next') counts as that command.
Shell checks run outside single quotes and heredoc bodies (those often run elsewhere, over ssh or in python).
Fails open: any error means no output and exit 0.
"""
import datetime, json, os, re, sys

KIT = os.path.expanduser(os.environ.get("SYSADMIN_KIT", "~/sysadmin-kit"))
PLATFORM = "mac" if sys.platform == "darwin" else "linux" if sys.platform.startswith("linux") else sys.platform


def bash_major(shell):
    """The running bash's major version, asked of the binary itself (3 for macOS's /bin/bash, 5 on Debian)."""
    import subprocess
    try:
        out = subprocess.run([shell, "-c", "echo ${BASH_VERSINFO[0]}"], capture_output=True, text=True, timeout=2)
        return int(out.stdout.strip())
    except Exception:
        return None




def session_shell(data):
    """The shell that runs this session's commands: the start-up record made by the role hook (roles/shells/<session>),
    else CLAUDE_CODE_SHELL, else SHELL. The environment alone is not enough: a session keeps its start-up shell when
    the settings change, but its environment takes the new value."""
    sid = str(data.get("session_id") or "")
    if re.fullmatch(r"[A-Za-z0-9_-]{8,80}", sid):
        try:
            with open(os.path.join(KIT, "roles", "shells", sid), encoding="utf-8") as f:
                v = f.read().strip()
            if v:
                return v
        except OSError:
            pass
    return os.environ.get("CLAUDE_CODE_SHELL") or os.environ.get("SHELL", "")

# Commands that work on one system and fail on the other, each tested on macOS (Darwin 25) and Debian 13. Checked only in the part of a command that runs here: outside single quotes and
# heredocs, and before any `ssh`.
_CP = r"(?:^|[;&|(]\s*|\$\(\s*|\b(?:sudo|then|do|else|xargs|env)\s+)"
NOT_ON = {
    "mac": [(re.compile(_CP + r"timeout\s"), "`timeout` (not on macOS): use the Bash tool's own timeout, or perl -e 'alarm shift; exec @ARGV' N cmd"),
            (re.compile(r"\bsed\s+(?:-[a-zA-Z]+\s+)*-i(?:\s+['\"]?s/|\s+-e\b|\s*$)", re.M), "`sed -i` without a suffix (macOS sed needs -i ''): use -i '' here, or python3 for both"),
            (re.compile(r"\bdate\s+(?:-\S+\s+)*(?:-d\b|--date)"), "`date -d` (macOS date uses -j -f or -v): use python3 for dates on both"),
            (re.compile(r"\bstat\s+(?:-\S+\s+)*(?:-c\b|--format)"), "`stat -c` (macOS stat uses -f): use python3 os.stat, or stat -f here")],
    "linux": [(re.compile(r"\bsed\s+(?:-[a-zA-Z]+\s+)*-i\s+(?:''|\"\")"), "`sed -i ''` (GNU sed reads '' as a file name): use sed -i on Linux"),
              (re.compile(r"\bdate\s+(?:-\S+\s+)*-[vj]\b"), "`date -v`/`-j` (macOS only): use date -d on Linux, or python3"),
              (re.compile(r"\bstat\s+(?:-\S+\s+)*-f\s+%"), "`stat -f %...` (macOS form): use stat -c on Linux"),
              (re.compile(_CP + r"(?:pbcopy|pbpaste|launchctl|tmutil|osascript|scutil|diskutil|networksetup|sw_vers)\b"), "a macOS-only tool")],
}

ZSH_SPLIT = re.compile(r"\bfor\s+\w+\s+in\s+(\$\w+|\$\{\w+\})(?=\s*(;|\bdo\b|$))", re.M)
# A command kept in a variable and run as `$B args`: zsh runs the whole string as one command name (3 Dec, 8 Dec).
ZSH_VARCMD = re.compile(r"(?:^|[;&|(]\s*|\$\(\s*)\$\{?\w+\}?\s+[^=\s]", re.M)
# zsh ties these lower-case names to PATH, FPATH, CDPATH and MANPATH: setting one replaces the search path.
ZSH_TIED = r"(path|fpath|cdpath|manpath)"
ZSH_PATH = re.compile(r"\bfor\s+" + ZSH_TIED + r"\b"
                      r"|(^|[;&|{]\s*|\b(do|then|else|local|typeset|declare|export|readonly|integer)\s+)" + ZSH_TIED + r"="
                      r"|\bread\s+(-\S+\s+)*" + ZSH_TIED + r"\b", re.M)
BASH4 = [
    (re.compile(r"\b(declare|typeset|local)\s+-[a-zA-Z]*A\b"), "associative arrays (declare -A)"),
    (re.compile(r"\b(mapfile|readarray)\b"), "mapfile/readarray"),
    (re.compile(r"\$\{\w+(,,?|\^\^?)\}"), "case changes like ${var,,}"),
    (re.compile(r"&>>|\|&"), "&>> or |&"),
    (re.compile(r"\bcoproc\b"), "coproc"),
    (re.compile(r"\bdeclare\s+-n\b"), "name references (declare -n)"),
    (re.compile(r"\$\{\w+@[QEPAa]\}"), "${var@Q}-style transforms"),
]
GLOBSTAR = re.compile(r"(^|\s)[^\s'\"]*\*\*/")

READ_VERB = r"\b(cat|head|tail|less|more|grep|egrep|fgrep|rg|sed|awk|jq|strings|xxd|od|tac|nl)\b"
SECRET_PATH = (r"(\S*\.env(?![\w.-]*example)\b|\S*config\.php\b|\S*upsmon\.conf\b|\S*secrets/\S+|\S*rclone\.conf\b"
               r"|\S*\.netrc\b|\S*_ed25519\b(?!\.pub)|\S*id_rsa\b(?!\.pub)|\S*\.key\b)")
SECRET_READ = re.compile(r"(?!cat\s*[>|<])" + READ_VERB + r"[^|;&\n]*?" + SECRET_PATH)  # `cat > file` writes
SECRET_CMD = re.compile(r"\bocc\s+config:(list|system:get\s+(objectstore|dbpassword|secret|passwordsalt|mail_smtppassword))\b"
                        r"|\bdocker\s+inspect\b(?![^|;&\n]*(\s-f\b|--format))"
                        r"|\bprintenv\s*($|[|;&)])|\bsystemctl\s+show-environment\b", re.M)
NAMES_ONLY = re.compile(r"\bcut\s+-d\s*['\"]?=['\"]?\s*-f\s*1\b|s/=\.\*//|\bgrep\s+-[a-zA-Z]*[qclL]"
                        r"|\bsed\s+-n\s+['\"]s/\^[A-Z][A-Z0-9_]*=")  # names only, counts, or one named field

# A change is a command in command position (after ; && || | ( ' $( or bash/sudo/exec/python3...), not a mention of it
# in a grep or a note (a first version warned on a grep that only named a script).
CMDPOS = (r"(?:^|[;&|('`]\s*|\$\(\s*|\b(?:bash|sh|exec|sudo|then|do|else|env|nohup|time|xargs|python3(?:\s+-\w+)*)\s+)"
          r"\"?(?:[\w./~${}-]*/)?")
CHANGE_CMDS = [
    r"git\s+(?:-C\s+\S+\s+)?push\b",
    r"gh\s+pr\s+(?:merge|create|close|edit|ready)\b", r"gh\s+(?:release|repo)\s+(?:create|delete|edit)\b",
    r"systemctl\s+(?:--\S+\s+)*(?:restart|start|stop|reload|enable|disable|mask|unmask|daemon-reload|reboot|poweroff)\b",
    r"docker\s+(?:run|pull|restart|stop|rm|kill)\b",
    r"docker\s+exec\s+(?:-\S+\s+)*\S+\s+(?:php\s+)?occ\s+\S*:(?:set|delete|enable|disable|install)\b",
    r"docker\s+compose\b[^|;&\n]*\s(?:up|down|restart|stop|rm|pull)\b",
    r"(?:apt|apt-get)\s+(?:-\S+\s+)*(?:install|upgrade|full-upgrade|dist-upgrade|remove|purge)\b", r"nft\s+-f\b",
    r"(?:reboot|shutdown|poweroff)\b(?!-)",
    r"move-to-deleted\.sh\b",
    # Add your own deploy, release and DNS scripts here, in command position.
]
CHANGE = re.compile(CMDPOS + "(?:" + "|".join(CHANGE_CMDS) + ")", re.M)
WL_CALL = re.compile(r"(^|[\s/;&|])wl\s+(pre|result|note|did|head|asked|back)\b")


def strip_heredocs(cmd):
    return re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n.*?\n\1\b", "", cmd, flags=re.S)


def strip_quoted(cmd):
    return re.sub(r"'[^']*'", "''", strip_heredocs(cmd))  # single-quoted strings (ssh remote commands, bash -c '...')


def bash4_hits(text):
    return [label for rx, label in BASH4 if rx.search(text)]


def role_session(data):
    sid = str(data.get("session_id") or "")
    return os.environ.get("SYSADMIN_ROLE") == "1" or (
        re.fullmatch(r"[A-Za-z0-9_-]{8,80}", sid) is not None and os.path.exists(os.path.join(KIT, "roles", "sysadmin", sid)))


def open_prechecks():
    """Today's pre-checks with no result yet, paired as wl and the end-of-turn check pair them."""
    path = os.path.join(KIT, "worklog", datetime.date.today().strftime("%Y-%m-%d") + ".md")
    opened = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^- (\d{1,2}:\d{2}) (Pre-check|Result):", line)
                if m and m.group(2) == "Pre-check":
                    opened.append(m.group(1))
                elif m and opened:
                    opened.pop()
    except OSError:
        # No worklog today means no pre-check today, as long as the kit has a worklog folder at all (found on Linux,
        # 8 Dec: a first command of the day was not warned).
        return [] if os.path.isdir(os.path.join(KIT, "worklog")) else None
    return opened


def bash_checks(data, cmd, warn):
    unquoted = strip_quoted(cmd)
    runs = session_shell(data)
    ZSH = runs.endswith("zsh")
    OLD_BASH = runs.endswith("bash") and (bash_major(runs) or 99) < 4
    if ZSH and ZSH_SPLIT.search(unquoted):
        warn.append("This Bash tool runs zsh, which does not split an unquoted $var in `for x in $var`: the loop "
                    "runs once with the whole string. Use an array, ${=var}, a while-read loop, or `bash -c`.")
    if ZSH and ZSH_VARCMD.search(unquoted):
        warn.append("zsh runs `$VAR args` with the whole value of VAR as one command name, so a command kept in a "
                    "variable with spaces or options fails ('no such file or directory'); a single path works. Use a function: "
                    "f() { ssh -F ... host \"$@\"; }.")
    if ZSH and ZSH_PATH.search(unquoted):
        warn.append("In zsh, `path` (like fpath, cdpath, manpath) is tied to PATH: using it as a loop or "
                    "read variable, or assigning it, replaces the command search path, and every later "
                    "command in that shell fails with 'command not found'. Use another name (p, f, file).")
    if OLD_BASH:
        hits = bash4_hits(unquoted) + (["`**` recursive globs (no globstar)"] if GLOBSTAR.search(unquoted) else [])
        if hits:
            warn.append("This Bash tool runs macOS's /bin/bash 3.2, which lacks " + ", ".join(hits) +
                        ". Use find, plain arrays, or run the part on Linux.")
    if re.search(r"(>|\btee\s+(-a\s+)?)\s*\S+\.sh\b", cmd):
        hits = bash4_hits(cmd)
        if hits:
            warn.append("The .sh file written here uses bash 4+ syntax (" + ", ".join(hits) + "). Fine on Linux; "
                        "macOS's /bin/bash is 3.2 and fails on it.")
    here = re.split(r"\bssh\b", strip_heredocs(cmd), maxsplit=1)[0]  # quotes kept: sed's script is quoted
    hits = [] if WL_CALL.search(here) else [label for rx, label in NOT_ON.get(PLATFORM, []) if rx.search(here)]
    if hits:
        warn.append("This runs on " + ("macOS" if PLATFORM == "mac" else "Linux") + " (detected), where " +
                    "; ".join(hits) + ".")
    body = strip_heredocs(cmd)
    if not WL_CALL.search(body):
        m = SECRET_READ.search(body) or SECRET_CMD.search(body)
        if m and not NAMES_ONLY.search(body):
            warn.append("This reads a file or setting that can hold secrets (`" + m.group(0).strip()[:60] + "`). Print "
                        "only named non-secret fields, or names only (cut -d= -f1); never print it whole and filter "
                        "afterwards: a filter that does not match the format shows everything (four slips, each a "
                        "changed secret). If the values are needed, a program should read them, not the session.")
        c = CHANGE.search(body)
        if c and "--dry-run" not in body and role_session(data):
            opened = open_prechecks()
            if opened is not None and not opened:
                warn.append("This looks like a change (`" + c.group(0).strip()[:40] + "`) and today's worklog has no "
                            "open pre-check. Write `wl pre` first (the owner's words, the target read, a test, the way "
                            "back, others, cost, keys). If it is not a change, go on.")


def main():
    data = json.load(sys.stdin)
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    warn = []
    if tool == "Bash":
        bash_checks(data, inp.get("command") or "", warn)
    elif tool in ("Write", "Edit"):
        path = inp.get("file_path") or ""
        text = inp.get("content") or inp.get("new_string") or ""
        if path.endswith(".sh") or re.match(r"#!\s*/(usr/)?bin/(env\s+)?bash", text):
            hits = bash4_hits(text)
            if hits:
                warn.append(f"{path} uses bash 4+ syntax (" + ", ".join(hits) + "). Fine on Linux; macOS's "
                            "/bin/bash is 3.2 and fails on it.")
    if warn:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "additionalContext": "Shell guard: " + " ".join(warn)}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
