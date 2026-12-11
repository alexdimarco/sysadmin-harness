#!/bin/bash
# install.sh: set up the sysadmin harness in a kit folder (default ~/sysadmin-kit).
#   bash install.sh [--yes] [kit folder]
# First the base plugin, limen-harness (github.com/alexdimarco/limen-harness): the harness is a specific-purpose kit
# on top of it. If Claude Code has no limen-harness 0.5.2 or later, it is installed from its own marketplace, after a
# yes on the terminal (or with --yes). That is the one change this script makes outside the kit folder.
# Copies the hooks, tools and templates into the kit, never over a file that is already there (those are listed and
# left alone), and writes <kit>/settings-hooks.json with the kit's path filled in.
# It does NOT change ~/.claude: merging the hooks into settings.json and the section into CLAUDE.md are yours to do
# (steps printed at the end), so nothing starts acting on a session before you have read it.
# Way back: remove the hook entries you merged, then move the kit folder aside.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
yes=0
if [ "${1:-}" = "--yes" ]; then yes=1; shift; fi
kit="${1:-$HOME/sysadmin-kit}"
case "$kit" in *"'"*|*'"'*|*'\'*|*'|'*|*'&'*) echo "the kit path may not contain quotes, backslashes, | or &: $kit" >&2; exit 2 ;; esac
mkdir -p "$kit"
kit=$(cd "$kit" && pwd -P)
command -v python3 >/dev/null || { echo "python3 is needed" >&2; exit 1; }

# Where are we? The hooks detect this again each time they run; this is for the settings and the report below.
case "$(uname -s)" in
  Darwin) system=macOS ;;
  Linux)  system=Linux ;;
  *)      system="$(uname -s) (untested: macOS and Linux are the tested systems)" ;;
esac
bash_path=$(command -v bash || true)
[ -n "$bash_path" ] || { echo "bash is needed" >&2; exit 1; }
bash_major=$("$bash_path" -c 'echo ${BASH_VERSINFO[0]}')
notes=""
if [ "$system" = macOS ]; then
  notes="$notes
  - macOS: the login shell is usually zsh; settings-hooks.json sets CLAUDE_CODE_SHELL=$bash_path so the agent's
    commands run in bash (zsh's word splitting, its path variable and its 'no matches found' caused repeated slips).
  - $bash_path is bash $bash_major: the shell guard warns about bash 4+ syntax and about GNU-only commands
    (timeout, sed -i without a suffix, date -d, stat -c)."
elif [ "$system" = Linux ]; then
  for t in bwrap socat; do
    command -v "$t" >/dev/null || notes="$notes
  - Linux: '$t' is missing; Claude Code's sandbox needs bubblewrap and socat (install them from your distribution)."
  done
  notes="$notes
  - Linux: bash $bash_major; the shell guard warns about macOS-only forms (sed -i '', date -v, stat -f, pbcopy...)."
fi

# The base plugin first (Alex DiMarco, 10 Dec 2026: the base "would be for any agent"; the specific-purpose
# harnesses check that the most recent one is installed and install it first).
BASE_MARKET=alexdimarco/limen-harness
BASE_MIN=0.5.2
base_state() {  # prints: ok|old <plugin id> <version>, missing, or nocli
  command -v claude >/dev/null || { echo nocli; return 0; }
  claude plugin list --json 2>/dev/null | python3 -I -c '
import json, sys
want = tuple(int(x) for x in sys.argv[1].split("."))
try:
    items = json.load(sys.stdin)
except ValueError:
    items = []
best = None
for p in items if isinstance(items, list) else []:
    pid = str(p.get("id", ""))
    if pid.split("@")[0] != "limen-harness" or not p.get("enabled"):
        continue
    try:
        v = tuple(int(x) for x in str(p.get("version", "")).split(".")[:3])
    except ValueError:
        v = (0,)
    if best is None or v > best[1]:
        best = (pid, v, str(p.get("version")))
print("missing" if best is None else "%s %s %s" % ("ok" if best[1] >= want else "old", best[0], best[2]))
' "$BASE_MIN"
}
base=$(base_state)
case "$base" in
  ok\ *) echo "base plugin: ${base#ok } (at least $BASE_MIN) ok" ;;
  nocli) notes="$notes
  - The base plugin was not checked: no 'claude' command here. Install it in Claude Code before the harness:
      claude plugin marketplace add $BASE_MARKET && claude plugin install limen-harness@limen-harness" ;;
  old\ *@synced\ *) notes="$notes
  - The base plugin here is claude.ai's copy, ${base#old }, older than $BASE_MIN: upload the new one on claude.ai
    (from github.com/$BASE_MARKET). A second copy from GitHub is not installed beside it." ;;
  *)
    what="not installed"; [ "$base" = missing ] || what="at ${base#old }"
    answer=n
    if [ "$yes" -eq 1 ]; then answer=y
    elif [ -t 0 ]; then
      printf 'The base plugin limen-harness %s or later is %s. Install it now from github.com/%s? [y/N] ' "$BASE_MIN" "$what" "$BASE_MARKET"
      read -r answer || answer=n
    fi
    if [ "$answer" = y ] || [ "$answer" = Y ]; then
      claude plugin marketplace add "$BASE_MARKET" >/dev/null 2>&1 || true   # already added is fine
      if [ "$base" = missing ]; then claude plugin install limen-harness@limen-harness
      else claude plugin update limen-harness@limen-harness; fi
      base=$(base_state)
      case "$base" in
        ok\ *) echo "base plugin: ${base#ok } installed ok" ;;
        *) echo "the base plugin is still $base after installing: see 'claude plugin list'" >&2; exit 1 ;;
      esac
    else
      notes="$notes
  - The base plugin limen-harness $BASE_MIN or later is $what. Install or update it before using the harness:
      claude plugin marketplace add $BASE_MARKET && claude plugin install limen-harness@limen-harness"
    fi ;;
esac

kept=""
put() {  # put <source> <destination> [mode]
  if [ -e "$2" ]; then kept="$kept
  $2"; return 0; fi
  mkdir -p "$(dirname "$2")"
  cp "$1" "$2"
  [ -n "${3:-}" ] && chmod "$3" "$2"
  return 0
}
stub() {  # stub <destination> <first line>
  [ -e "$1" ] && return 0
  mkdir -p "$(dirname "$1")"
  printf '%s\n' "$2" > "$1"
}

for d in worklog logs method roles/sysadmin deleted packages; do mkdir -p "$kit/$d"; done
mkdir -p "$kit/secrets" && chmod 700 "$kit/secrets"

for f in wl covered ledger keys-saved.py pack-keys.py move-to-deleted.sh; do put "$here/bin/$f" "$kit/bin/$f" 755; done
for f in role.py turn_end_check.py shell_guard.py command_log.py; do put "$here/hooks/$f" "$kit/hooks/$f" 755; done
for f in PRECHECK.md TURN.md STANDING-ORDERS.md SECURITY-RULES.md method-rule.md; do put "$here/templates/$f" "$kit/$f"; done
put "$here/templates/keys-left-out.txt" "$kit/method/keys-left-out.txt"
stub "$kit/method/decisions.md" "# Decisions: the owner's, in their words, newest first, each dated and numbered"
stub "$kit/method/METHOD.md" "# How we work: ways of working, each with the date and the reason it was adopted"
stub "$kit/PLAYBOOKS.md" "# Playbooks: procedures done for real, one numbered item each, with the date first done"
stub "$kit/WORKSHEET.md" "# Worksheet: projects and their state | project | state | next step | way back |"

sed -e "s|@KIT@|$kit|g" -e "s|@BASH@|$bash_path|g" "$here/settings/hooks.template.json" > "$kit/settings-hooks.json"
python3 -I -c 'import json,sys; json.load(open(sys.argv[1]))' "$kit/settings-hooks.json"

# Pipe tests: every hook must exit 0 on sample input and print valid JSON or plain text.
sid="install-test-$$"
printf '{"session_id":"%s","hook_event_name":"UserPromptSubmit","prompt":"hello","cwd":"/"}' "$sid" \
  | SYSADMIN_KIT="$kit" python3 -I "$kit/hooks/role.py" >/dev/null
printf '{"session_id":"%s","hook_event_name":"Stop","stop_hook_active":false}' "$sid" \
  | SYSADMIN_KIT="$kit" python3 -I "$kit/hooks/turn_end_check.py" >/dev/null
printf '{"tool_name":"Bash","tool_input":{"command":"true"}}' | python3 -I "$kit/hooks/shell_guard.py" >/dev/null
echo "hooks answer sample input: ok"

echo
echo "Installed in $kit on $system (bash $bash_major at $bash_path)."
[ -n "$notes" ] && echo "Notes:$notes"
[ -n "$kept" ] && echo "Already there, left unchanged:$kept"
cat <<EOF

Next, by hand:
1. Read $kit/settings-hooks.json, then merge its "env" and "hooks" into ~/.claude/settings.json (keep a copy of
   the old file). New sessions pick them up; running ones keep their old shell until restarted.
2. Add $here/templates/CLAUDE-section.md to ~/.claude/CLAUDE.md, with <kit> replaced by $kit.
3. Fill in $kit/STANDING-ORDERS.md with the owner, and set the "Last reviewed:" date in SECURITY-RULES.md.
4. Put $kit/bin on your PATH, or call the tools by their full path.
5. Optional: settings/permissions.example.json shows the sandbox and deny list this harness runs with.
6. Start a session and type "sysadmin role on". The checklist should appear on your next prompt.
EOF
