#!/bin/bash
# move-to-deleted.sh: move files to a deleted folder instead of deleting them.
#   move-to-deleted.sh "<reason in a few words>" <path>...
# They land in <deleted>/<YYYY-MM-DD>/<reason>/files/<original full path>, and MANIFEST.md in that folder records
# what, when, why and the command that puts each one back. Only the owner empties deleted folders.
# <deleted> is $SYSADMIN_KIT/deleted when that folder exists, else ~/deleted (on a server: run as root, it becomes
# /root/deleted). To run it on a server without installing it:
#   ssh root@<server> "bash -s -- '<reason>' /path/one /path/two" < move-to-deleted.sh
# (the reason in single quotes INSIDE the double-quoted remote command, or ssh splits it into words)
# Why: every removal stays reversible, and the agent never needs a delete permission.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <reason> <path>..." >&2; exit 2; }
why="$1"
reason=$(echo "$why" | tr 'A-Z' 'a-z' | tr -cs 'a-z0-9' '-' | sed 's/^-//; s/-$//' | cut -c1-60)
[ -n "$reason" ] || { echo "the reason is empty" >&2; exit 2; }
shift
kit="${SYSADMIN_KIT:-$HOME/sysadmin-kit}"
if [ -d "$kit/deleted" ]; then base="$kit/deleted"; else base="$HOME/deleted"; fi
dir="$base/$(date -u +%Y-%m-%d)/$reason"
mkdir -p "$dir/files"
man="$dir/MANIFEST.md"
[ -f "$man" ] || printf '# Moved here instead of deleted\n\nReason: %s\n\n' "$why" > "$man"
for p in "$@"; do
  [ -e "$p" ] || [ -L "$p" ] || { echo "not found, skipped: $p" >&2; continue; }
  abs=$(cd "$(dirname "$p")" && pwd -P)/$(basename "$p")
  case "$abs" in "$base"/*) echo "already in the deleted folder, skipped: $abs" >&2; continue ;; esac
  dest="$dir/files$abs"
  [ -e "$dest" ] && dest="$dest.$(date -u +%H%M%S)"
  mkdir -p "$(dirname "$dest")"
  size=$(du -sh "$abs" 2>/dev/null | cut -f1)
  mv "$abs" "$dest"
  printf -- '- %s UTC: `%s` (%s)\n  - put back: `mv "%s" "%s"`\n' \
    "$(date -u '+%Y-%m-%d %H:%M')" "$abs" "${size:-?}" "$dest" "$abs" >> "$man"
  echo "moved: $abs -> $dest"
done
