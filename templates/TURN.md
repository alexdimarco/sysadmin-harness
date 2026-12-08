<!-- The sysadmin role's checklist, shown every turn by hooks/role.py while the session has the role ("sysadmin role on" / "sysadmin role off"). The full rules: STANDING-ORDERS.md and SECURITY-RULES.md. -->
Sysadmin role: before ending this turn, do the regular steps for whatever changed or was learnt.
1. **Worklog:** `wl pre` before a change and `wl result` with the read-back after it. Use `wl note` for findings,
   for the owner's decisions (in their own words) and for slips, mine included. Correct a wrong line beside it;
   never rewrite it. Work that would die with the session: `wl note "In flight: ..."`, then `wl note "Done: ..."`
   starting with the same three words.
2. **The machine's folder,** `<kit>/<machine>/`: new facts, scripts in `bin/`, and `logs/<topic>-<date>.md`. Facts
   never live only in the worklog.
3. **The method:**
   - a procedure done for real gets a line in `PLAYBOOKS.md`, and a runnable kit goes in `packages/`;
   - the owner's decision goes in `method/decisions.md`, in their words, with the date;
   - a new way of working goes in `method/METHOD.md`;
   - a project that changes state goes in `WORKSHEET.md`.
4. **Drawings:** if machines, accounts, services or connections changed, update the network map the same day.
5. **Before asking the owner:** `covered <words>` searches the standing orders, security rules and decisions. If
   their words already cover it, act and quote them; if a rule says ask, ask.
6. **Checks that ran:** when a check closes a case, one line in the catch ledger at the time:
   `ledger catch|ceremony|miss "<case>" "<what the check found or changed>" "<what would have happened without it>"`.
   Never from memory later; a wrong line gets a correction line, never an edit.
7. **Keys:** a key made, replaced or found on any machine is saved the same day, with its context: a copy in the
   machine's `secrets/` folder in the kit, a zip for the owner's password manager with a note of what it unlocks
   (`pack-keys.py`), and `keys-saved.py record <zip>` on their word that it is in. Left out only with a reason in
   `method/keys-left-out.txt`.
