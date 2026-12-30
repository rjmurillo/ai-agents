# Traveler record

The traveler record of an issue is its evidence in one list: each dispatch, run
start, outcome, verdict, PR, merge, exception entry and exit, and config change,
with the time, the lane and a pointer to the proof. One command reads it:

```bash
uv run python scripts/factory/traveler.py show --issue 1234
```

The output holds `events` in time order, `gaps` (what a complete record would
hold and this one does not), `conflicts` (a value that changed), `rejected`
(comments that were not used) and `last_recorded_at`. Work from before this
record has no events, or starts late. Nobody fills old issues in.

The record lives in append-only comments on the issue. A comment counts only
when `rjmurillo` wrote it, nobody edited it, and each event matches the schema
in `scripts/factory/traveler_events.py`. The account does not prove who acted,
because both runners and people use it: read `lane` as a claim, and open the
pointer for the proof. A deleted comment leaves no trace.

## Sync the record

Run this in step 6 of the cycle, on the working copy of the state, after the
last change to it and before the size bound removes a row:

```bash
uv run python scripts/factory/traveler.py sync --state-file "$STATE_FILE"
```

It posts the events that the state holds and the issue does not. It saves a
digest for each confirmed issue in `traveler_sync`, so an issue with no new
event costs no GitHub call. It never replaces a recorded value. To correct one,
post the event again with `record`. For an outcome, give the text after
`outcome:` in its ID as `--key`.

- Remove a `finished` entry only after a sync that ran with that entry in the
  file and does not list its issue in `failed` or `waiting`.
- One sync tries at most 20 issues. The others are in `waiting`, and the next
  sync takes them first.
- An observe-only run adds `--dry-run`.
- The first sync saves in `since` when the record starts: the first run of the
  oldest active worker, or `last_cycle.started_at` when that is earlier. Every
  sync skips work that ended earlier, and counts those entries in `skipped_old`.
- A `finished` entry needs a finish time with a time zone. The sync leaves it out
  until then, so keep the entry. Add the time only when a source proves it: an
  old entry with an unknown time stays as it is.
- `warnings` names each value or event that the sync left out. The sync also puts
  them in its one `failures` row, except entries with no finish time.
- Exit 0: store the state. Exit 3 (GitHub) or 4 (sign-in): the file holds the
  confirmed issues and one `failures` row. Store it, continue the cycle, and let
  the next sync try again. Exit 1 or 2: the file did not change. Record the
  failure, remove no `finished` entry, and continue. A sync never stops dispatch.
- When `show` lists a `rejected` comment that a sync wrote, remove the issue's
  key from `traveler_sync`. The next sync posts the events again.

The sync reads these fields. Leave out what you do not know:

| Event | From the state |
|---|---|
| `dispatch` | `thread_id`, `launched_at` (UTC) and `config_version` of a worker |
| `run_start` | each `attempts` row: `run`, `kind`, `at` (UTC) and `lane`, with the `thread_id` of the worker |
| `pr` | `pr` |
| `verdict` | each `verdicts` row: `{"pointer", "head", "result", "by", "at"}`, with the review URL, the full SHA that it judged, `approve` or `changes`, and the lane |
| `merge` | `pr`, `head` (the merged PR head) and `merged_at` of a merged entry |
| `outcome` | `outcome`, `finished_at` (or `abandoned_at`), and the first usable link in `evidence` |
| `exception_enter`, `exception_exit` | each row in `exceptions`: `id`, `issue`, `name`, `entered_at`, `exited_at`, `reopened_at`, `pointer` |
| `config_change` | each `config_changes` row |

The [dispatch guard](dispatch-guard.md) copies the worker's fields to the finished
entry, so store new `verdicts` on the worker before its `ended` event. Give
`pr`, `head` and `merged_at` in the `ended` event of a merge. A late merge
replaces the outcome of its entry, so an earlier outcome that no sync posted is
lost. Post the verdict of a late merge with `record`.

An `exception_exit` says that June cleared the exception, or that the guard closed
it, for example with the issue. The same row can open again, for example after a
failed [recheck](dispatch-guard.md#rechecks). The record then gets a new entry. Its
ID ends with `reopened_at`, and its `pointer` is the last link that a sync finds in
the row's `evidence`. The row keeps only its last exit and its last return. An older
one that no sync posted is lost, and `show` names no gap for it. A numeric `pointer`
is a check run ID, and the record holds the link to that run. A workflow run ID
gives a dead link.

The comments are public, so an event holds no free text. The sync publishes only
the fields above, and never reads `pending_launch`. It leaves out a value that is
not a page in this repository, a T3 thread or run ID, or a commit SHA. A
name in `exceptions` holds lowercase letters, `_` and `-`. Its ID is that name
with numbers, such as `worker_stalled:7:2026-12-29T18:00:00Z`. The sync publishes
a hash of a thread or run ID that holds a path or the
session ID of a provider. A reader refuses a comment that breaks these rules.
The `failures` row holds a count and a hash. The printed `error` and `warnings`
hold the text.

## Record one event by hand

A lane with no state file posts its own event. `--lane` is a route in
[`router.yaml`](../router/router.yaml), or the role that acted, such as `critic`:

```bash
uv run python scripts/factory/traveler.py record --issue 1234 --kind verdict \
  --lane critic --result approve --head "$HEAD_SHA" --at 2026-12-29T18:00:00Z \
  --pointer https://github.com/rjmurillo/ai-agents/pull/1250 --dry-run
```

Remove `--dry-run` to post it. Every kind needs a pointer or a `--key`. A
`verdict` needs `--pointer`, `--head` and `--result`. A `pr` or `merge` takes the pull
request URL. An `outcome`, `exception_enter`, `exception_exit` or
`config_change` needs `--key`: the thread ID, the exception ID, or the cycle ID.
An `outcome` also needs `--result` and its finish time as `--at`. Give a
`run_start` its dispatch thread as `--thread`. `--detail` takes one word, such as
`nudge`: put an explanation on the page that the pointer names. The same event
twice posts once.

All three commands need `uv` and a `gh` sign-in. `sync` and `record` post only as
`rjmurillo`, because a reader rejects a comment from any other account. A
`--dry-run` posts nothing and skips that check.
