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
| `--merged-at ISO` | Tests whether fewer runs failed after a merge. It takes no other time flag. |

### Test a merge

`--merged-at` compares two groups that the merge time fixes:

- Before: all runs that started in the 7 days before the merge, also those from before an
  earlier close of the issue.
- After: the first 100 runs that started after the merge. A session with no agent reply counts
  only when it shows the failure. A workflow run belongs to the side on which it was created.

The verdict comes from Fisher's exact test, one-sided, at the level 0.025
(`scripts/friction_judge/merge_verdict.py`):

| Output | Meaning |
|---|---|
| `measurable: false` | Fewer than 100 of the first runs have ended, or the source has no run from before the merge. The entry stays pending. A failure that is too rare does not wait for the 100 runs. It stays `measurable: false` only until 1 day after the merge: see the last row. |
| `moved: true` | A drop is shown: at most `most_failures` of the 100 runs failed. |
| `moved: false` | No drop is shown. This does not say that the fix failed. |
| `most_failures: null` with `measurable: true` | The failure is too rare: even 0 failures in 100 runs can be chance. The command says this 1 day after the merge, because a run from before it can still be open until then. An example is 10 failures in 300 runs. |

A session has ended when its last record is 6 hours old. The Actions history holds only
completed runs, so a workflow run counts as ended 1 day after its creation: an older run can
still be open until then. A run that stays open longer, for example one that waits for an
approval, is left out. When it ends, the command fails for that key, and the entry stays
pending. A long open session among the first 100 holds the verdict back. For a
scorer key, a run is a session that the judge scored: the judge scores a sample, and the
ledger does not name the other sessions. The judge can score a session that is still open,
and the command counts that session as ended. A failure that comes later is in the count
only when a later cycle scores the same session again.
A session that starts again after 6 quiet hours, or a rerun, can still change a count, and
with it the verdict. The live check therefore records the first verdict and does not read
again.

A drop does not prove that the fix caused it. The test assumes that one failure tells nothing
about the next run, but bad periods on `main` last for days. The real error rate is therefore
well above 0.025. This command measures it with blocks of the real history of the pytest
workflow, 2026-11-06 to 2026-12-30:

```bash
uv run --frozen python -m tests.friction_judge.drop_simulation
```

| History | Failed runs | A useless fix passes |
|---|---|---|
| Last 7 days, calm | 37 of 195 | 9% |
| Last 14 days | 91 of 319 | 19% to 24% |
| All 54 days | 461 of 994 | 24% to 28% |

The blocks have a mean length of 20 runs (`MEAN_BLOCK` in the script). Longer blocks keep more
of a bad period. With `MEAN_BLOCK` set to 100, a useless fix passes in 35% of the trials over
all 54 days, and still longer blocks give more: 39% with 500.

The first number of a range is for a merge right after a cluster, the second for a merge at a
random time. In the calm week, a fix that removes half of the failures passes in 53% of the
trials, and one that removes three quarters in 89%. Trust a drop less for a key that covers
many causes, such as `actions:red:<workflow>`, than for a key that names one error.

Add a pattern in a pull request that changes the rubric's table. The `other` rows
in the ledger show which causes repeat without a name.
