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
| `ended` | `issue`, `thread_id`, `outcome`, `evidence` | A worker merged, abandoned, or stalled. A valid handoff is not an end. It can also hold `pr`, `head`, `step`, `pointer`, `finished_at`, `abandoned_at`, `merged_at`, and `attempt_receipt`. `pr` is a number, and `head` is the full SHA. Always give the merged `head` with `merged`. The guard refuses a merge without it while the issue has an exception to close that owes more than the train slot, also when that exception opens in the same cycle. |
| `failure` | `issue`, `thread_id`, `id`, `outcome`, `step`, `error`, `at` | One failed run, call, or required check. Leave out `thread_id` for a launch. `id` is its run, request, or check run ID. `step` is a stable name: for a check, its exact name on GitHub. For a check, always give the `head` that it ran on. `error` names the failing test, file, or line, not only the exit status. `at` is the end of the run. Give it when GitHub shows it. |
| `cycle_failed` | `source`, `error` | A read or write that the cycle needs failed. `source` is lowercase words and short numbers joined by `_` or `-`, such as `gh` or `t3_read`. |
| `issue_closed` | `issue` | An issue closed that has an open exception or a pending recheck, or that has `failures` and no active worker or pending launch. |
| `pick` | `issue`, `body_edited_at`, `abandoned_at`, `merged_at`, `reopened_at`, `merges` | A candidate from dispatcher step 4. Give `abandoned_at` when an archived entry holds the last abandon. For an issue with a verified merge, give the `mergedAt` of its last PR, the time of its last `reopened` event, and the number of its merges in the state and the archive as `merges`. The guard refuses a pick that opened again without that number. It also refuses to launch an issue when one of its merges has no time and the pick gives no `merged_at`. |
| `clear` | `id`, `by`, `disposition`, `evidence`, `reason`, `at` | June cleared an exception. Only June decides one. `at` is the time of June's comment. A clear counts once. The guard ignores one that is older than the last clear of the row, or than the cycle that gave the row back to June. |
| `rechecked` | `id`, `step`, `head`, `run`, `at`, `result` | A check that failed in an exception ran again. See [rechecks](#rechecks). |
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
- **Failed rechecks.** After `failed_rechecks` failed rechecks of one exception, the
  guard refuses a `relaunch` or a `rewrite` for it, and reports the row to June once for
  each refused clear. June closes the work or applies the `blocked:human` rule. After
  that close a pass can still come, but a pick gives the row back to June. That is not a
  failed recheck, because no step ran. After a `blocked_human` clear, the pick that
  follows the release of the label can launch again, until the next failed recheck.
- **Merges.** An issue that opens again after its merge can launch again. At
  `merges_per_issue` merges it goes to June as an `attempt_cap` first, and the
  row holds the count in `merges`. Only June's `relaunch` of that row lets it pass, or
  the release of its label when no rechecks are left, and only until its next merge.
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
  `seen`, `last_reported_at`, `cleared`, `failed_at` with the time of its first failure,
  and `owed`. A row for an abandon also holds the time of the abandon as `abandoned_at`. A closed row stays for 14 days. A row with a pending recheck stays until
  the recheck has a result. For a row that passed on a head that did not merge, the 14
  days start again as `kept_at` while the issue has a live worker. A row that June dropped expires, so an issue that
  opens again later than that starts with no rechecks.
- `owed` on an exception: one entry for each step that failed, with its `kind`, the time
  of its last failure, and the newest 20 `runs` that failed. A check also holds its `passes` by
  head. Any other step holds its `proof`. The guard never removes an entry.
- `merge` on an exception: the newest merge of the issue since the first failure.
- `merges` on an exception that the merge cap opened: the number of merges at that time.
- `recheck` on an exception, from its first exit: the `result`, the number of `failed`
  rechecks, the time and the cycle of the exit as `since` and `cycle`, and the live
  `launches` at that time. `clear_at` is the time of June's last clear, and `relaunch_at`
  is that time when June gave a `relaunch`, or a `blocked_human` on a row with no
  rechecks left. A later clear of another kind, or a new merge cap on the row, removes
  it. `refused_at` is the time of the last clear that the guard refused. `dropped` says
  that June dropped it. `settled` says that no later fact can change the result. After a failed recheck the row also holds `reopened_at`. `held_slot` marks a
  cleared row that only a held train slot opened again.
- The row of the active train slot has `merge_train` as its `step`. Its `pointer` and
  `head` stay from the event that opened the row. Each step that the holder got stuck on
  is one more entry in `owed`, and `failed_step` names the last one.
- `guard_cycles`: this cycle, the cycle before it, and the last cycle that read every
  active worker.
- `silence` and `stillness` on a worker: the clocks of the bounds above.
- `reason` on a finished entry, when the outcome alone does not say why the worker
  ended.
- `seen_at` on a merged entry: the cycle in which the guard saw the merge.

A record with no `issue_bounds` is from before the guard. The first run counts the
stalled and abandoned entries in `finished` and `history`, and adds the field. Never add it as an
empty object by hand.

## Exception reports

The program lists each new [exception](../protocol.md#exception-state) under
`reports`, each open one again after a day, and each pending recheck again after
`pending_recheck_days` days. Put its `id` in the line to June. In
the next cycle, find that `id` in a completed final message, then give the guard a
`reported` event with the time of that message. A runner that gets a receipt for its
message at once gives the event at once.

## Rechecks

June's clear lets the work continue. It does not show that the step now works, and
neither does a closed issue or a body edit. A merge proves a launch or the whole
attempt, but never a check. The row lists each step that
failed in `owed`, and a cleared row holds a `recheck` with the result `pending`. The
exception is closed only when each of those steps runs again and passes. A body edit counts
once: the guard ignores an edit from before the abandon, or from before the last time that
the row came back to June.
[`routes.json`](routes.json) names the action for each kind of step under `rechecks`:

| Kind | Step that failed | What the guard takes as a pass |
| --- | --- | --- |
| `check` | A check, or `grade` | A `rechecked` event with the result `passed` |
| `launch` | A launch | A live worker that launched after the clear, or a merge that the guard saw after the failure |
| `merge_train` | The active train slot | A slot that is free in a later cycle than June's clear |
| `cycle` | `cycle:<source>` | One whole healthy cycle |
| `work` | The whole attempt, or a run that never started or lost its provider | A merge of the issue after the failure |

The kind comes from the event, not from the name of the step.

A `launch` decision lists each step that the issue still owes under `rechecks`. Put the
ID, the step, and its `run` action in the brief of the worker.

The runner gives the `rechecked` event, never the worker. Read the check on GitHub:

```json
{"kind": "rechecked", "id": "<exception id>", "step": "<step that failed>", "head": "<full SHA>", "run": "<ID of the new check run>", "at": "<end of that run>", "result": "passed"}
```

- `run` is a new run that ended after the last failure of that check. The guard answers
  `not a recheck` for a known or older run, and for a step that the row does not owe as a
  check.
- A check can lose its name on GitHub. June then names the check that took its place in
  the clear. Give the event with the `step` of the row and the run of that new check.
- Give the event for an open row too. The pass then counts from June's clear.
- For a step that is not a check on GitHub, such as a failed call, `run` is the ID of
  the new run or request in which the step passed.
- Give `failed` when the step failed on the head that the worker handed over. While
  the worker still repairs it, a red run is a `failure` event. A failed recheck gives
  the exception back to June. One event does this for each cleared row of the issue that
  owes the check. A later failure of the same check cancels its older pass,
  also in quota outage mode. A run that never started or lost its provider cancels none.
- Before an `ended` event with `merged`, give the event on the merged head for each
  check that the issue still owes, or that passed on another head. A merge on a head
  with no pass gives the exception back to June. The close of the issue does not close
  that row, also when June did not clear it before the merge. Only June does.
- A closed issue drops no check, whatever its close reason, because anyone can close an
  issue. A cleared row that owes only a `launch` or the `work` has nothing to run then, so
  its result is `waived`. A launch that failed again after June's clear stays with June.
  If the issue opens again, or its work merges, the recheck is due again.

## Exception clears

June closes an [exception](../protocol.md#exception-state) with a comment on #8236.
The comment has the heading `Factory dispatcher exception clear` and a fenced JSON
block with one event for the [dispatch guard](dispatcher.md#dispatch-guard):

```json
{"kind": "clear", "id": "<exception id>", "by": "june", "disposition": "relaunch", "evidence": "<link>"}
```

The runner already reads every comment on #8236 for the finished history. Require
`rjmurillo` as author and an unedited body, as for an archive comment. Give the
guard each clear whose `id` is an open exception or a pending recheck in the state,
with the time of the comment as `at`. Leave out the others,
because they are done. The issue is locked, so this is the same trust as the ledger.
A worker never posts there. For a `close` of work that nobody will do, June adds
`"reason": "not_planned"` or `"reason": "duplicate"`. The guard then drops the
recheck, until the issue opens again or its work merges. A `close` with no such reason says that the work is done, so the recheck
stays due. June can post that `close` for a pending recheck too. Before cutover, June's local runner puts the event in
the facts itself.
