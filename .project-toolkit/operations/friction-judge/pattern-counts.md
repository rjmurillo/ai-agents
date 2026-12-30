# Counts over the window

The judge keeps the counts of three kinds of open issue up to date: a scorer pattern, a
tool failure from the transcripts, and a red workflow from the Actions history.

## Scorer patterns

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
- **Filing plan.** `updated` lists the open issues whose body `file` replaces.
  `not_updated` gives the reason for each one it leaves alone. The runner cannot name
  a duplicate for a pattern key.
- **Old run directory.** `ingest` exits 2 when `recurrence.json` is missing or has
  another version. Run `scan` again in a new run directory.
- **Trust.** An issue holds a pattern key only when its body starts with that marker.
  Only an issue from the ledger author, the repository owner, or the
  author of a closed ledger holds a pattern key or restarts its count.

## Tool failures and red workflows

One cycle reads only the hours since the last one. A failure that repeats every day then
looks small in every cycle. So `file` counts each open issue with a
`transcripts:tool-failure:` or `actions:red:` key again, every cycle:

- **Count window.** The same window and the same restart as for a pattern.
- **Source.** The transcripts on the judge's host, or the Actions history of the default
  branch. The count covers what that source still holds. After a move to another host, the
  tool failure counts cover the sessions of the new host.
- **Discovery.** A cycle still finds a new problem with the scan thresholds, in the scan
  window. A new issue starts with the count of the count window.
- **Issue body.** `file` replaces the body, also when no failure is left: write notes in
  comments. The new body keeps the failure text or the workflow path from the old one.
- **No count.** `file` leaves the body alone when the source is unavailable, the run
  history is incomplete, no run is in the window, or the body does not name the failure or
  the workflow of its key. `not_updated` in the filing plan gives the reason.
- **After a close.** `file` opens no new issue when fewer failures than the scan minimum
  follow the close, or when it cannot count the runs since the close.
- **Trust.** The same rule as for a pattern.

Hub findings keep the count of the cycle that filed them.

## Check a count

List the runs behind a count. The command is read-only:

```bash
uv run --frozen python -m scripts.friction_judge recurrence --key scorer:factory-efficiency:pattern:late-cheap-check
```

| Flag | Effect |
|---|---|
| `--until ISO` | Ends the count at this time. The start moves with it, so a merge time gives the counts from before the fix. |
| `--since ISO` | Starts the count at this time. It leaves out a session that also has a row from the window before, so no session is on both sides of a merge. |
| `--sessions N` | Counts only the first N scored sessions from the start. |
| `--merged-at ISO` | Compares the runs before a merge with as many runs that started after it. A session with no agent reply counts only when it shows the failure. After the merge, a session with a record in the last 6 hours is still open: it can still fail, so it is no pass yet. It takes no other time flag. |

`--merged-at` takes the newest runs before the merge that hold `min_failed_runs` failures
(the loop's blueprint), or all runs in the window when they hold fewer. The output says
`measurable: false` until the same number of runs follows the merge, so a quiet hour does not
pass for a fix. It is also false when neither side shows a failure. As many failures after
the merge as before are measurable at once, with `moved: false`: more runs cannot lower
that count, because a session that is still open keeps its place in it. Here a workflow run belongs to the side on which it was created.

`moved: true` says only that fewer runs failed after the merge. One failure less is enough,
and chance alone can cause that. It does not prove that the fix had an effect. The full
comparison skips open sessions, so its result can still change when several long ones end.

Add a pattern in a pull request that changes the rubric's table. The `other` rows
in the ledger show which causes repeat without a name.
