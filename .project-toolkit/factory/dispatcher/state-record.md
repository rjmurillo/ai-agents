# Factory dispatcher state record

This file holds the shape of the state record, the config version that a cycle
pins, and the record check. The [state contract](README.md#state-contract) says
what each entry keeps, and [State](README.md#state) says where each runner keeps
the record.

## Record shape

The schema name is `factory-dispatcher-state/v1`:

```json
{
  "schema": "factory-dispatcher-state/v1",
  "mode": "observe-only",
  "cycle": 0,
  "written_at": "2026-12-19T02:15:00Z",
  "last_cycle": {"run": null, "owner_thread_id": null, "owner_run_id": null, "started_at": null, "finished_at": null, "milestone": null},
  "cutover": null,
  "director_trial": null,
  "config": null,
  "config_changes": [],
  "traveler_sync": {},
  "pending_launch": null,
  "quota_outage": null,
  "dispatch_cycles": [],
  "quota_reports": [],
  "blocked_human_reports": [],
  "exceptions": [],
  "merge_train": {"waiting": [], "active": null},
  "tier_b_incidents": {},
  "tier_a_promotions": {},
  "active_workers": [],
  "observed_workers": [],
  "finished": [],
  "skipped": [],
  "would_launch": [],
  "failures": []
}
```

- `mode` is `observe-only` or `live`.
- `director_trial` carries June's optional, single-use grant and its results
  as described in the [director charter](../director.md). An older record
  without this field has no trial grant.
- The seed record has no owner. Once a cycle claims the ledger, its T3 run
  owns it until T3 confirms the run has ended. `finished_at` records the
  final ledger write for verification.
- Older records with no `pending_launch` have no outstanding reservation, after
  the history check in [Check the state record](#check-the-state-record).
- Older records with no `quota_outage`, `dispatch_cycles`, `quota_reports`, or
  `blocked_human_reports` start with no outage, history, or pending report.
- `written_at` is the runner's own write time. The lost-update check uses the
  confirmed comment body and `updatedAt` from GitHub.
- `observed_workers` lists live T3 threads whose title starts with
  `Factory: issue ` that this runner did not launch in standalone dispatcher
  observation records. For director observations, count these workers against
  the 6-worker cap and skip their issues in the receipt without writing the
  ledger.
- `would_launch` is the standalone dispatcher's proposed-pick field. Director
  observations report proposed picks in the task thread.
- `cutover` records who lifted observe-only and when.
- `exceptions` holds the work that June owns. Only the
  [dispatch guard](dispatch-guard.md#state-fields) writes its rows. An older
  record without it has no open exception.
- The guard also adds `issue_bounds` and `guard_cycles` in its first run, so the
  shape above leaves them out. Never add `issue_bounds` by hand: an empty one
  hides the attempts that the first run counts.
- `config` and `config_changes` hold the [config version](#config-version). An
  older record without them has no pin yet.

## Config version

The dispatcher config is the set of checked-in files that a cycle reads as its
rules: the [charter](../director.md), the [protocol](../protocol.md), the
[standing rulings](../threads.md), the [grading](../grading.md) rules, this
folder, and `router.yaml`, [`QUOTA.md`](../router/QUOTA.md) and
[`ANALYSIS.md`](../router/ANALYSIS.md) in `router/`, and the
`scripts/factory/dispatch_*.py` files of the
[dispatch guard](dispatch-guard.md). The
[worker effort test](../router/WORKER-EFFORT-TEST.md) adds its page,
`worker-effort-test.yaml`, the `scripts/factory/effort_test*.py` files, and the
five programs that they take rules from: `model_frontier_pairs.py`,
`model_frontier_report.py`, `model_frontier_rows.py`, `model_frontier_switch.py`
and `router_capture.py`. The config version is the last commit on the
first-parent line of `main` that changed one of them. A `*.schema.json` file is
not a rule. A change on `main` takes effect at the next cycle, never inside a
running one.

Pin the version in the working copy of the state, before the write that claims
the cycle, so one write stores both. Run it from a checkout that holds no other
work, because these commands move that checkout:

```bash
git fetch origin main
git switch --detach origin/main
uv run python scripts/factory/dispatcher_state.py pin --state-file "$STATE_FILE" --cycle "$CYCLE_ID"
git switch --detach "<commit from the output>"
```

- `STATE_FILE` is the state JSON, or a file with the whole ledger comment body.
  The command keeps the text around the `json` block. The dispatch guard takes
  only the JSON: give it the content of the block, and put its `--out` back into
  the block as compact JSON.
- `CYCLE_ID` is the new `last_cycle.run` for the T3 runner and the `cycle`
  number for June's local job. The same ID keeps its pin, so an interrupted
  cycle that resumes ends under the version it started with. A new ID takes the
  current version.
- Read every definition and run the guard from the checkout at the `commit` in
  the output, also when you read another copy to get here. A cycle that resumes
  goes back to its older commit.
- When the version differs from the last pinned one, the command adds a
  `config_changes` row: `cycle`, `at`, `from`, `to`, and the `issues` with an
  active worker or a pending launch. It keeps the 20 newest rows.
- An observe-only run writes no ledger. Add `--dry-run`, and put the commit and
  the version in the task receipt.
- If the command fails, do not launch, steer or merge anything. Without a saved
  pin, a cycle that resumes can change version. Correct the record as the
  message says, and pin again. If it still fails, record the failure and end
  the cycle. On the T3 runner, an invalid record follows the
  [trust check](README.md#state): stop, and report it in the task receipt.

Copy `config.version` to `config_version` in each new `pending_launch`, then to
the worker entry. The [dispatch guard](dispatch-guard.md) copies it to the finished
entry, with the worker's `thread_id` and `launch_base_sha`. The version says which rules
launched a worker. It does not freeze them: each cycle applies its own pinned
rules, while [saved routes](dispatcher.md#saved-routes) and saved request
arguments stay as they are.

## Check the state record

```bash
uv run python scripts/factory/dispatcher_state.py check --state-file "$STATE_FILE"
uv run python scripts/factory/dispatcher_state.py upgrade --state-file "$STATE_FILE"
```

`check` compares a record with [`state.schema.json`](state.schema.json), which
holds the record shape above. It exits 1 when a section is missing or has the
wrong type, and names the fix. A field that the contract does not define is a
warning, because no rule keeps it current. Run it after an upgrade of these
files and when June audits a runner. A failed check does not stop a cycle.

`upgrade` adds each missing section with its empty value, keeps a backup, and
prints the command that restores it. It never adds `active_workers` or
`finished`, because their absence means lost data: restore them from the last
good record. It refuses to add `pending_launch`, `merge_train`,
`tier_b_incidents` or `tier_a_promotions` until you look for
[their history](dispatcher.md#merge-train-state) and add `--history-checked`.
Stop the runner first, or run it on the working copy inside a cycle.
