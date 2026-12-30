# Dispatch guard reference

The [dispatcher](dispatcher.md#dispatch-guard) calls `scripts/factory/dispatch_guard.py`
in every cycle. This page holds what the program reads, what it writes, and when it
ends a worker. Exit 0 means that the decisions stand. Exit 2 means that the state or
the facts break the contract. Exit 3 means that a file did not open. The program
writes no state on exit 2 or 3, and keeps every state field that it does not own.

## Facts

```json
{
  "now": "2026-12-29T18:00:00Z",
  "cycle": "<ID of this cycle>",
  "relay_ok": true,
  "workers": [
    {"issue": 1234, "readable": true, "run_count": 4, "progress": "<head SHA>", "open_pr": 1250}
  ],
  "events": [
    {"kind": "ended", "issue": 1234, "thread_id": "<thread ID>", "outcome": "stalled", "evidence": ["<link>"]}
  ]
}
```

- `relay_ok` is false when T3 gives no answer to a call that names no worker, such
  as `t3_thread_list`. The program then opens the failed cycle on its own.
- `workers` needs one row for every active worker in the first call of a cycle.
  Send `[]` when no worker is active. Leave `workers` out of a later call in the
  same cycle. A cycle that failed before it could read the workers leaves it out too,
  gives the `cycle_failed` event, and picks nothing. Set `readable` to false when `t3_thread_read` fails, whatever the
  error. `run_count` is the number of runs on the thread. `progress` is the newest
  work of that worker on GitHub: the pushed head SHA, or the link of its newest
  issue comment when it has no branch. Use null when it has none. Read it from
  GitHub, even when the thread is unreadable.
- `history` holds the archived `finished` entries. Give it when the state has no
  `issue_bounds`, so the first run counts the attempts in the archive too. Send `[]`
  when there is no archive.
- `events` holds what happened since the last cycle:

| Kind | Fields | Use |
| --- | --- | --- |
| `ended` | `issue`, `thread_id`, `outcome`, `evidence` | A worker merged, abandoned, or stalled. A valid handoff is not an end. It can also hold `pr`, `head`, `step`, `pointer`, `finished_at`, `abandoned_at`, and `attempt_receipt`. `pr` is a number, and `head` is the full SHA. |
| `failure` | `issue`, `thread_id`, `id`, `outcome`, `step`, `error` | One failed run, call, or required check. Leave out `thread_id` for a launch. `id` is its run, request, or check run ID. `step` is a stable name, such as the check name. `error` names the failing test, file, or line, not only the exit status. |
| `cycle_failed` | `source`, `error` | A read or write that the cycle needs failed. `source` is lowercase words and short numbers joined by `_` or `-`, such as `gh` or `t3_read`. |
| `issue_closed` | `issue` | An issue closed that has an open exception, or that has `failures` and no active worker or pending launch. |
| `pick` | `issue`, `body_edited_at`, `abandoned_at` | A candidate from dispatcher step 4. Give `abandoned_at` when an archived entry holds the last abandon. |
| `clear` | `id`, `by`, `disposition`, `evidence` | June closed an exception. Only June decides one. |
| `reported` | `id`, `at` | A confirmed message to June named the exception. |

A `failure` has one of these outcomes: `failed`, `never_started`,
`provider_failure`, `launch_rejected`, or `launch_unresolved`. Any word that the
program does not know goes to the exception state.

## Routes

- `done`: the worker merged. The slot is free.
- `retry`: the same worker or launch gets another try under the rules that its
  `to` field names.
- `fresh_worker`: the slot is free now, and the issue is a pick in this same
  cycle. The brief of the fresh worker names each ID in `earlier_threads`. It says
  that an earlier worker can still act, so the fresh worker looks for its branch,
  PR, and comments first, and continues them instead of a second PR.
- `takeover`: as `fresh_worker`, and the fresh worker takes over the open PR.
- `exception`: June owns the issue under the
  [exception state](../protocol.md#exception-state).

## Bounds

All limits are in [`routes.json`](routes.json).

- **Worker attempts.** An issue gets `worker_attempts_per_issue` workers that end
  without a merge. The last one opens the `attempt_cap` exception. Only a `clear`
  from June or a merge restarts the count. A body edit or a reopen does not. This is
  not the run count in [attempts per merged PR](dispatcher.md#attempts-per-merged-pr).
- **Same failure.** The same outcome, step, and error in `same_failure` separate
  runs ends the worker as `stalled`. The signature ignores times, IDs, and
  durations. The count belongs to the issue, so a new cycle or a fresh worker does
  not restart it. New work on GitHub removes only the older `never_started` and
  `provider_failure` rows from the count, because it shows that runs start again. The
  first read of a worker only sets the start, because its branch can hold old work.
  An issue that closes with no active worker or pending launch loses its failures
  and keeps its attempts.
- **Unreadable worker.** After `unreadable_cycles` cycles the slot is free and the
  issue goes back to the queue. A good read or new work on GitHub restarts the
  count. When two or more workers are active and none is readable, one cause can
  hide them all. The guard then opens a failed cycle at once, and that cycle counts
  only toward the longer bound `all_unreadable_cycles`.
- **No handoff.** `runs_without_handoff` runs or `cycles_without_progress` cycles
  with no new work on GitHub end the worker and open an exception. A worker that
  waits for the train is exempt. The worker that holds the active train slot keeps
  it, and the exception goes to June.
- **Launch decision.** A `launch` decision covers one launch in its own cycle. The
  reservation and the worker carry that cycle as `launch_cycle`. A launch with another
  cycle or none opens an `unguarded_launch` exception.
- **Unresolved launch.** The third lost reply moves `pending_launch` into an
  exception. The queue continues, and that issue stays closed to new launches.
- **Active train slot.** A `merged` event from the `thread_id` in the slot frees it
  in the same write. No other event frees it, because the grant can still act: the
  guard keeps the worker and opens an exception. A slot that names no live worker
  opens one too. Its clear holds only after the runner
  [releases the slot](dispatcher.md#merge-train).

The guard counts cycles in which T3 answered, so an outage or a paused schedule
ends no worker. It ends no worker in quota outage mode. An event that names an
earlier thread never ends the worker that owns the issue now. A late `merged` from
an ended thread changes its finished entry to `merged`. An ended worker leaves
`active_workers` in the same write that opens its exception. If the runner removes
a worker without the guard, the guard still counts it as an attempt. If the state
holds two workers for one issue, the guard keeps the one that it knew. It ends the
other as `stalled` and opens an `unguarded_launch`.

## State fields

The [state record](README.md#state-contract) holds these fields. Only the program
writes them.

- `issue_bounds`: for each issue, `worker_attempts`, the `failures` by signature with
  their run IDs, the `launch` that the guard allowed, `live` with the thread that
  owns the issue, and `cleared_at`. The ledger is public, so a signature is a hash
  and never the error text.
- `exceptions`: work that June owns. Each row holds `id`, `issue` (null for a failed
  cycle), `name`, `entered_at`, `exited_at`, `pointer`, `step`, `head`, `evidence`,
  `seen`, `last_reported_at`, and `cleared`. A closed row stays for 14 days. The row
  of the active train slot has `merge_train` as its `step`. Its `failed_step` and its
  `evidence` name the failed step that the holder last got stuck on, when the guard
  knows one. Its `pointer` and `head` stay from the event that opened the row.
- `guard_cycles`: this cycle, the cycle before it, and the last cycle that read every
  active worker.
- `silence` and `stillness` on a worker: the clocks of the bounds above.
- `reason` on a finished entry, when the outcome alone does not say why the worker
  ended.

A record with no `issue_bounds` is from before the guard. The first run counts the
stalled and abandoned entries in `finished` and `history`, and adds the field. Never add it as an
empty object by hand.

## Exception reports

The program lists each new [exception](../protocol.md#exception-state) under
`reports`, and each open one again after a day. Put its `id` in the line to June. In
the next cycle, find that `id` in a completed final message, then give the guard a
`reported` event with the time of that message. A runner that gets a receipt for its
message at once gives the event at once.

## Exception clears

June closes an [exception](../protocol.md#exception-state) with a comment on #8236.
The comment has the heading `Factory dispatcher exception clear` and a fenced JSON
block with one event for the [dispatch guard](dispatcher.md#dispatch-guard):

```json
{"kind": "clear", "id": "<exception id>", "by": "june", "disposition": "relaunch", "evidence": "<link>"}
```

The runner already reads every comment on #8236 for the finished history. Require
`rjmurillo` as author and an unedited body, as for an archive comment. Give the
guard each clear whose `id` is an open exception in the state. Leave out the others,
because they are done. The issue is locked, so this is the same trust as the ledger.
A worker never posts there. Before cutover, June's local runner puts the event in
the facts itself.
