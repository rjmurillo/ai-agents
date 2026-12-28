# Pattern counts

One cycle scores at most `max_sessions` sessions, so one cycle cannot show that a
problem repeats. The friction judge adds up the sessions that name the same pattern:

- **Key.** A pattern has the key `scorer:<scorer>:pattern:<pattern>` and one open
  issue. A verdict with the pattern `other` keeps a key for its own incident, and
  its count covers one cycle only. Two incident names are not proof of one cause.
- **Counts.** `failed_runs` is the distinct sessions that show the pattern.
  `total_runs` is all distinct sessions that the scorer scored. A session that two
  cycles scored counts once. A session with the label `insufficient_evidence` counts
  in neither number, because nobody could judge it. Its row stays in the ledger. A row counts
  only when its whole time span is in the window. A row with no time counts nowhere.
- **Count window.** Both counts start at the same time: `window.recurrence_hours`
  before the scan, or the last close of an issue for the key when that is later.
  A closed issue restarts the count, so a fixed problem is not filed again for
  sessions from before the fix. An issue that closes between `scan` and `file` gets
  no new issue in that cycle.
- **Record.** Each ledger record holds one `scored` row for every scored session,
  passing sessions too. Records from before 2026-12-28 have no rows, so they add
  to neither count. `scan` copies the rows in the window to `recurrence.json`, also
  from a ledger that closed inside the window. The ledger is public, so only an `other`
  row holds text that a model wrote: its incident name.
- **Issue body.** `file` replaces the body of the open issue with the new counts
  every cycle, also when no failed session is left in the window. Write notes in
  comments, because the next cycle removes them from the body. When no session was
  scored in the window, the body says `unmeasured`, so the issue leaves `ready`. Close the issue of a pattern that you
  remove from the rubric, because no cycle updates it.
- **Cost.** Two rows of one session that cover the same time count once, with the
  larger token number.
- **Filing plan.** `updated` lists the open pattern issues whose body `file` replaces.
  `not_updated` gives the reason for each one it leaves alone. The runner cannot name
  a duplicate for a pattern key.
- **Old run directory.** `ingest` exits 2 when `recurrence.json` is missing or has
  another version. Run `scan` again in a new run directory.
- **Trust.** An issue holds a pattern key only when its body starts with that marker.
  Only an issue from the ledger author, the repository owner, or the
  author of a closed ledger holds a pattern key or restarts its count.

To check a count, list the sessions behind it. The command is read-only:

```bash
uv run --frozen python -m scripts.friction_judge recurrence --key scorer:factory-efficiency:pattern:late-cheap-check
```

| Flag | Effect |
|---|---|
| `--until ISO` | Ends the count at this time. The start moves with it, so a merge time gives the counts from before the fix. |
| `--since ISO` | Starts the count at this time. It leaves out a session that also has a row from the window before, so no session is on both sides of a merge. |
| `--sessions N` | Counts only the first N scored sessions from the start. |

Add a pattern in a pull request that changes the rubric's table. The `other` rows
in the ledger show which causes repeat without a name.
