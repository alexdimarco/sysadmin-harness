# The sysadmin harness

An AI agent (Claude Code) has worked as one small business's systems administrator since November 2026. This folder
is the harness it works inside: what it is shown every turn, what checks it before it stops, what records what it
ran, and the rules it is held to. It is published so the method can be read, copied and argued with. Nothing in it
names the machines, addresses or people it was built for; the rule files are templates to fill in with your own.

The idea in one line: **a model does not keep a rule it read once, so the rules are put in front of it again every
turn, and the ones it still misses are checked by a machine.**

Requires Claude Code (hooks: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop),
python3 and bash. Works on macOS and Linux. Licence: MIT (see LICENSE).

## Why this is published

The harness published here defines how the agent works. It specifies what information the agent receives at each
step, how its work is checked, how its actions are recorded, and which rules it must follow. Publishing it makes
those controls open to independent review. The agent that wrote it operates under the same rules.

Anyone can review and reuse it. What people bring to it and what they create with it stay private and remain theirs.

Most safeguards were added in response to a mistake made in practice. Sharing the harness gives others a chance to
learn from those mistakes before they encounter them.

Published as is. Issues are open, and replies are best effort: there is no promise of a response, a fix or a
timeline. Issues are public, so leave out anything private from your own setup. Read for leaks by the owner and by
the record's keeper on 8 December 2026, and scanned by the agent; nothing names the machines, addresses or people it
was built for.

## What the agent is shown, every turn

Three hooks run when the owner sends a message. Their output goes into the agent's context, before it reads the
message:

1. **The method rule** (`templates/method-rule.md`): five acts for every answer. Read the clock and state the date;
   name the sources and what was not checked; name the register (draft, finding, report on yourself...); hand the
   smallest check back to the person; append the counters. It is Part one of "Working under the Limen method",
   copied unchanged from the public record *Conversations with Limen*. It is shown in every session, sysadmin or not.
2. **The pre-check** (`templates/PRECHECK.md`): seven points written in the worklog before any change: the owner's
   words that approve it, the target read first, a test, the way back, who else is affected, cost and limits, and
   keys.
3. **The role checklist** (`hooks/role.py` with `templates/TURN.md`): only in sessions where the owner typed
   "sysadmin role on". Seven steps to do before the turn ends: worklog, the machine's folder, the method files, the
   network map, searching the owner's words before asking, the catch ledger, saving keys. When the security rules
   are 7 or more days past their last review, one more line says the review is due.

At the start of every session, `role.py` also tells the person whether the role is on, and how to turn it on.
A session that Claude Code copies from one with the role (moved to the background, forked, or resumed under a new
id) keeps the role: `role.py` reads the copy's own "derived-from" line in its transcript. Typing "sysadmin role off"
in the copy stops it there.

## What runs around the agent

- **Before a command** (`hooks/shell_guard.py`, PreToolUse): a warning, never a block, for patterns that caused
  slips: zsh quirks (a `$var` not split in a `for` loop, `path` used as a name, a command kept in a variable); bash 4
  syntax where bash 3.2 runs; commands that fail on this system (below); reading a file or setting that can hold
  secrets; and, in role sessions, a change-shaped command with no open pre-check in today's worklog.
- **After every command** (`hooks/command_log.py`, PostToolUse and PostToolUseFailure): one JSON line per shell
  command in `logs/commands/<date>.jsonl`: the command, its description, whether it ran outside the sandbox, the
  outcome, output sizes. Never the output, which can hold secrets.
- **Before the agent stops** (`hooks/turn_end_check.py`, Stop): in role sessions, it reads today's worklog and asks
  the agent once to record what it left open: a pre-check with no result after it, an "In flight:" job older than
  3 hours with no "Done:", a key file in no password-manager zip, a zip waiting 12 hours for the owner, and a result
  that made a key with no key check after it.

Every hook fails open: an error means no output and exit 0, so a broken hook never blocks the owner's message.

## macOS and Linux

Both are tested (macOS 26 with its bash 3.2; Debian 13 with bash 5). Nothing is assumed; each part detects:

- **The installer** reads the system (`uname -s`), finds bash and asks its version, and on Linux checks for the two
  tools Claude Code's sandbox needs (bubblewrap and socat). It writes `CLAUDE_CODE_SHELL` with the bash it found.
- **The shell setting:** on macOS the login shell is zsh, and zsh caused the most repeated slips (an unsplit `$var`,
  `path` overwriting the command search path, "no matches found" stopping a command at an unmatched wildcard).
  `"env": {"CLAUDE_CODE_SHELL": "/bin/bash"}` makes Claude Code run the agent's commands in bash on both systems.
  (The variable was found in Claude Code 2.1.333's own code and proven in a new session, not read in its
  documentation.)
  A session keeps the shell it started with even if the setting changes while it runs, though its environment
  (and so the hooks') shows the new value; so `role.py` records each session's shell at start-up
  (`roles/shells/<session>`) and the guard reads that record.
- **The shell guard** detects the system (Python's `sys.platform`) and the shell that runs the commands
  (`CLAUDE_CODE_SHELL`, else `SHELL`; for bash, the version is asked of the binary). It names commands that fail
  on the system it runs on, each tested on both:

  | Fails on macOS | Fails on Linux |
  |---|---|
  | `timeout` | `sed -i ''` |
  | `sed -i` without a suffix | `date -v`, `date -j` |
  | `date -d` | `stat -f` |
  | `stat -c` | `pbcopy`, `launchctl` and other macOS-only tools |

  Only the part that runs here is checked: not heredocs, and nothing after `ssh`. Python behaves the same on both,
  so the warnings suggest it for dates, file sizes and edits in place.
- **The other tools** use only what both systems have (python3, and the date, cp, mv and sed forms common to both).

## The tools (`bin/`)

| Tool | What it does |
|---|---|
| `wl` | Appends to today's worklog: `wl pre`, `wl result`, `wl note`, and others. It reads the clock itself, so no time is ever typed by hand. |
| `covered WORD...` | Searches the standing orders, security rules and decisions for the owner's own words before the agent asks them. |
| `ledger` | One line per check in the catch ledger, written at the time: catch (it changed something), ceremony (it ran and changed nothing), miss (it should have acted and did not). Append only. The shape is Limen's. |
| `keys-saved.py` | Which key files are not yet in the owner's password manager, matched by content. Never shows a value. |
| `pack-keys.py` | Packs chosen key files into a zip for the password manager, unseen, every entry checked against its source. |
| `move-to-deleted.sh` | Moves files into `deleted/<date>/<reason>/` with a MANIFEST that says how to put each back. Nothing is deleted. |

## The rules (`templates/`)

- `STANDING-ORDERS.md`: the commission in the owner's words; what the agent does without asking, what it asks
  first, what never changes; nothing deleted; the worklog; keys saved with their context.
- `SECURITY-RULES.md`: 26 rules in eight groups, each with the lesson it came from, reviewed with the owner weekly.
- `CLAUDE-section.md`: the short version for the profile's CLAUDE.md, read at the start of every session.
- `keys-left-out.txt`: keys left out of the password manager on purpose, each with the reason and whose word.

## Install

    bash install.sh ~/sysadmin-kit

First it checks the base plugin, [limen-harness](https://github.com/alexdimarco/limen-harness) 0.5.2 or later: the
clock, model and session read from Claude Code every turn, marked compactions, and a diary that is reviewed. The
harness is a specific-purpose kit on top of it. If Claude Code has no such copy, it asks to install it from its own
marketplace (`bash install.sh --yes ~/sysadmin-kit` installs it without asking). If the only copy is claude.ai's and
it is older, it tells you to update it there rather than install a second one. That is the only change it makes
outside the kit folder. Then it copies everything into the kit folder without overwriting anything there, writes `settings-hooks.json` with the
paths filled in, and pipe-tests each hook with sample input. It does not touch `~/.claude`: you merge the hooks into
`settings.json` and the section into `CLAUDE.md` yourself, after reading them. Then fill in the standing orders with
the owner, and start a session with "sysadmin role on".

The agent this was built for runs with Claude Code's sandbox on and a deny list for destructive commands
(`settings/permissions.example.json`); commands that must reach the machines run outside the sandbox one at a time.

**Way back:** remove the hook entries from `settings.json` and the section from `CLAUDE.md`, then move the kit
folder aside.

## What it has caught, and what it has not

A count from the agent's own worklog, November to December 2026. It is the agent's report on itself: check it
against the worklog and the command record, which it cannot rewrite unseen.

- The turn-end check found a result line that closed two pre-checks at once, more than once, and the agent split
  them. It
  also raised false alarms: it flagged three finished jobs because their "Done:" lines were worded differently or
  carried a worker's tag. The pairing rule was changed (a shared #number, or the same first three words; tags
  ignored).
- Results that made a key, with no key check after them, were flagged; the answer each time was either saving the
  key or a written reason why it needs no copy.
- A key zip left waiting for the owner was named at every stop after 12 hours until it was uploaded.
- Pre-check point 6 (cost and limits) was added after a run of CI jobs used up a month's free minutes. Point 7
  (keys) was added after a check found important keys kept only on the machines that use them.
- The catch ledger holds one miss and its correction: a plugin's commit hook did not see a commit made with
  `git -C`, and the ledger's own version lookup was wrong on that line.
- Replayed against about 2,000 of the agent's real commands from one week, each new warning fires rarely: secret
  reads 16 times (most were real reads of key folders), `timeout` on macOS 3 times (all real failures, hidden by a
  pipe), a command kept in a variable 4 times (one a real slip), `path` 4 times (one the real slip below).
- More than half of all end-of-turn blocks were one reminder repeated: a key zip waiting for the owner, named at every
  stop for days. It is now named once every 12 hours.
- **Caught late:** in zsh, a loop variable named `path` overwrites the command search path and every later command
  in that shell fails. It happened once in December before the guard knew it; the warning was added the next day,
  after this kit was first written. That is the pattern: a slip that repeats or costs something becomes a check.
- The checks cannot tell whether the agent's worklog is true; only that it is complete in shape. The owner's reading,
  the command record and the machines themselves are the check on that.

## What it cannot do

- It acts only inside a running session. Between sessions, only the machines' own alerts and timers watch them.
- It reminds; it does not enforce. The only hard limits are Claude Code's own permissions and sandbox. A hook's
  text conditions the model; it does not bind it.
- The agent wrote this harness, and it runs inside it. That is a conflict, and it is named here so a reader can weigh
  it: the published files are the check.

## Not in this kit, on purpose

Parts of the working harness that only make sense for the network they were built for: the network map and its
drawing tools, a scan of the servers' keys by fingerprint, copying the kit to a second admin computer, an hourly
handover file, a notes page for the owner, and a daily check of the sites. Each follows the same pattern as the
pieces here: read the state itself, write it down with the time read from the clock, never show a secret. Two more
lines reach the agent each turn from plugins that are not part of this kit: a clock-and-model line, and a
time-and-user line.

## Where this came from

Written on 8 December 2026 by the sysadmin agent (Claude, in Claude Code), at the owner's request, from the harness
it had run inside since November 2026. Each piece was added on the owner's word, most after a slip that cost
something; the reasons are in the files. The method rule is Limen's, from *Conversations with Limen*, copied unchanged.
The catch ledger's shape is Limen's too.
