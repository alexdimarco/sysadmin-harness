<!-- The pre-check, shown every turn by a UserPromptSubmit hook. Edit the points to fit; keep them few. -->
Pre-check, before any change (not a read). Write it in the worklog first: `wl pre "..."`.
1. Approval: quote the owner's words that cover it (none = ask). An approval covers only what its words name.
2. Target: read its current state first.
3. Test: dry run or syntax check of the exact command; the tool's own help/usage for any command form not used before.
4. Way back: written down before acting.
5. Others: what else is running or affected right now (customers, backups, copies, other sessions), including any timer or job that runs from the files being changed, and anything scheduled to run soon.
6. Cost and limits: does it put work on anything metered or capped (CI minutes, AI calls, cloud storage or traffic, API rate limits)? Read this month's usage first.
7. Keys: does it make, replace or find a key, on any machine? Then the plan saves it the same day with its context (a copy in that machine's secrets/ folder in the kit and a zip for the owner's password manager).
Worklog times come only from `wl` (it reads the clock). After acting: `wl result "..."` with the read-back.
