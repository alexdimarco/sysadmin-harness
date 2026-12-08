#!/bin/bash
# install.sh: set up the sysadmin harness in a kit folder (default ~/sysadmin-kit).
#   bash install.sh [kit folder]
# Copies the hooks, tools and templates into the kit, never over a file that is already there (those are listed and
# left alone), and writes <kit>/settings-hooks.json with the kit's path filled in.
# It does NOT change ~/.claude: merging the hooks into settings.json and the section into CLAUDE.md are yours to do
# (steps printed at the end), so nothing starts acting on a session before you have read it.
# Way back: remove the hook entries you merged, then move the kit folder aside.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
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
