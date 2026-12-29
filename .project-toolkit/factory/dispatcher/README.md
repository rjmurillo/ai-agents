# Factory issue dispatcher

The dispatcher is the heartbeat of the lights-out factory. Each cycle it reads a
milestone-ordered queue of open issues in `rjmurillo/ai-agents`, starts worker
threads for the top picks, and follows each attempt to a merged PR or an
evidenced abandon. Richard ordered it on 2026-12-18.

- [dispatcher.md](dispatcher.md) is the canonical instruction body. Every
  runner reads it at the start of every cycle. Nobody embeds a copy. Change the
  dispatcher by a reviewed PR to that file.
- This README holds the contract around the body: cadence, caps, state, and the
  bindings for each runner.
- [../threads.md](../threads.md) lists the live factory threads and the standing
  rulings the dispatcher follows.

## Cadence and caps

| Setting | Value |
|---|---|
| Cadence | One cycle every 30 minutes |
| Active workers | At most 6 |
| New launches per cycle | At most 2 |
| Queue order | Milestones in order (v0.7.0, then Future); inside a milestone `priority:P0`, `P1`, `P2`, `P3`, then unlabeled; oldest issue number first inside a tier |
| Skips | `friction` label, a `blocked:human` label with a valid statement under the [protocol rule](../protocol.md#the-blockedhuman-label) (reported to June when first seen and daily while it stays, never silently; a label whose comment names no step that meets the protocol test is removed and the issue is eligible), an open native blocked-by dependency, an issue owned by an active worker or another live T3 thread, an abandoned issue whose body did not change since the abandon, an issue with a verified merge in the T3 state record |

Priority is the only sort key. Cost reaches the queue through the priority
label, which the friction judge sets from measured cost.

## State contract

The state record holds five things:

1. Active workers: issue number, thread id, launch time, and PR number when
   known. A pinned worker also records `launch_base_sha`, carried forward from
   the reservation only after verifying its checkout. A worker launched on a quota policy route records that
   provider instance, model and effort in `quota_route`. Any worker that takes the [OpenAI fallback](dispatcher.md#openai-fallback) records the switch in `fallback_route`. A worker entry keeps the last stall-nudge request and its T3 run ID
   in `stall_nudge`. `nudged_at` records a stall nudge that spent the worker's allowance and
   requires the matching `stall_nudge.run_id`. A send acknowledgement alone does not spend it. `attempts` lists the launch, relaunch and nudge runs that started, never a merge train grant, as [attempts per merged PR](dispatcher.md#attempts-per-merged-pr) defines.
2. Finished attempts: issue number, outcome (`merged`, `abandoned`, or
   `stalled`), and evidence links. An abandoned entry also stores
   `abandoned_at` (UTC). The skip rule "body has not changed since the abandon"
   reads the issue's `lastEditedAt` (GitHub GraphQL, the last edit of the issue
   body). The body changed when `lastEditedAt` is later than `abandoned_at`. A
   null `lastEditedAt` means the body was never edited. An abandoned entry
   with no `abandoned_at` stays skipped, with the reason "abandon time
   unknown", because the runner cannot prove the body changed. A `stalled`
   entry frees the slot; the body does not skip a stalled issue. Every new entry also stores `finished_at` (UTC), the worker's `attempts` list, and, for a merge, the PR number in `pr` ([example](dispatcher.md#attempts-per-merged-pr)). Older entries omit these fields and stay valid.
3. Skipped issues, each with its reason. The T3 ledger groups the issue numbers
   by reason to fit one cycle's results in the state comment.
4. Failures: the source (`gh`, `t3`, or the tool that failed), the time, and the error line. A spent [retry budget](dispatcher.md#retry-budget) adds the call, the step, the count, and the routes tried.
5. `blocked_human_reports`: `{issue, first_reported_at, last_reported_at}` per valid open `blocked:human` label.

The ledger also holds the [merge train and verification state](dispatcher.md#merge-train-state).

In live mode, keep an optional `attempt_receipt` with each finished entry.
Capture the issue number, task class, T3 thread ID, and the relevant T3 run
ID, timestamps, provider instance, selected model and explicit effort from
the T3 run read. For a merge, include the delivered PR URL and full head SHA
from the run's delivery evidence and confirm the same head on the merged PR.
For an abandon or stall, include the evidence link and the condition that
ended the attempt. Leave unavailable values null. When the terminal evidence
cannot be tied to a single run, keep the thread outcome and leave the run ID
null. Never use the dispatcher's current model defaults to fill an old run.
The history archive copies the receipt with the existing finished entry.

For each launch or nudge summarized in `dispatch_cycles`, retain the T3 run
ID when acknowledged, its requested selection, and the verified result.
Record a wave-killed run as a provider failure when there is provider evidence,
with the reason kept separately from the worker's terminal outcome.

If June has activated a quota policy for this runner, evaluate it before
reserving a new launch. Use the model, effort and provider instance that
June bound to the recommended route ID. A null recommendation defers the
launch to June. Preserve the launch selection in `pending_launch` before
calling T3 and keep it unchanged during retries of that request. See
[Quota forecasts and route selection](../router/QUOTA.md).

The state also names the [config version](#config-version) of the cycle.

Every write replaces the whole record in one atomic step. A file store uses a
temporary file and atomic rename. See each runner's binding below.

## State

Runners keep state in different places. Each place meets the state contract.

| Runner | State location |
|---|---|
| June's local job | `~/workspace/goals/hermes-orchestrator-experiment/hidden_files/factory-dispatcher-state.json` on June's VM. Temp file plus atomic rename. |
| T3 scheduled task | State comment `7859077862` and append-only history comments on GitHub issue [#8236](https://github.com/rjmurillo/ai-agents/issues/8236), "Factory dispatcher: state ledger". |

### Why the T3 task keeps state on GitHub, not in a file

Decision (2026-12-19): the T3 task keeps its current state in one GitHub issue
comment and archives finished attempts on the same issue. Reasons:

- **The run checkout is not a store.** Each run starts a fresh session, and the
  task does not own the checkout it runs in. Nothing in the scheduled task
  contract promises that a file one run writes still exists for the next run.
- **June must check the first clean cycle from her VM.** She has `gh` and the
  T3 relay there, not this workstation's disk. A GitHub record is readable from
  both hosts with the same command.
- **It matches the other factory runners.** The friction judge (ledger
  [#8196](https://github.com/rjmurillo/ai-agents/issues/8196)) and the
  improvement loop (ledger [#8197](https://github.com/rjmurillo/ai-agents/issues/8197))
  keep their state on GitHub, never on the host.
- **The task's own thread is not a store.** Each run starts a fresh session,
  so a session does not read earlier turns. Thread text is also not a typed
  record another program can parse.

How the ledger meets the contract:

- **One record, replaced whole.** The state is one JSON document in a fenced
  `json` block inside comment `7859077862`. A write is one `PATCH` of the
  comment body. GitHub stores the whole new body or keeps the old one, which is
  the atomic-rename property. GitHub keeps the edit history. Archive comments
  extend the finished history without enlarging the current state indefinitely.
- **Exclusive cycle lock.** The task runs only on the `richard-work` host.
  Before reading or writing state, open an interactive terminal on that host
  and run the command below. Continue only after it prints `locked`. Keep the
  terminal open across state reads, launches, nudges, and writes. Immediately
  before each ledger write, launch, and nudge, send a fresh nonce to the lock
  process and require its `locked <nonce>` reply. A closed session, timeout,
  or missing reply stops the cycle silently. Release it after the final write
  by sending `release`. Process exit also releases it. Leave the lock file in
  place so every cycle locks the same file. Set `last_cycle.finished_at` on
  the final write so June can verify the cycle.
- **T3 run ownership.** Record the dispatcher task's real T3 thread and run
  IDs as `last_cycle.owner_thread_id` and `last_cycle.owner_run_id`. In live
  mode, require the current thread to be the scheduled task's bound thread and
  the current run to be its active run. After acquiring the host lock and
  validating the ledger, check any different recorded owner in T3, even if
  `finished_at` is set. Take ownership only after T3 confirms that owner's
  run is terminal. A missing or inconclusive owner run prevents takeover.
  This gate still applies if the lock process exits. At the start of live
  dispatch or an authorized director trial, claim ownership in one confirmed
  write that replaces `last_cycle` with the owner IDs, a new cycle ID in `run`, the
  current `started_at`, and null `finished_at` and `milestone`.
  Before calling T3 to launch or send, confirm the ledger still names this
  run, then ask the lock process for a fresh reply. If an already-submitted
  launch loses its reply, the successor recovers the persisted request ID.
- **Trust check before writes.** After acquiring the lock, read the current
  comment. Require `rjmurillo` as author and last editor, then parse and
  validate the state record. On a failed read, failed trust check, or invalid
  record, stop without writing the ledger, launching, or nudging. The
  director records the failed read in its task receipt.
  A retry must read the existing history. The cycle never replaces unreadable
  state with an empty record. The issue is locked, so only collaborators can
  comment or edit.
- **Write launch intent first.** In live mode, reserve one pick at a time.
  Persist `pending_launch` with the issue number, reservation time and exact
  T3 launch arguments, including a new `clientRequestId`. Confirm this write
  before launching. After T3 returns, move the reservation into `active_workers`
  with the returned thread ID and any `quota_route` in one state write, even if the thread's run
  failed. If state cannot be written,
  stop launching and leave the last persisted reservation for recovery.
- **Recover an interrupted launch.** Evaluate the quota outage gate before
  processing `pending_launch`. While outage or parked-worker recovery is in
  progress, preserve the reservation and count it against the worker cap.
  Do not replay `t3_thread_launch` in that state. Once the runner returns to
  normal live dispatch, reconcile the reservation before selecting new picks.
  Reissue the same launch arguments with the saved `clientRequestId`, as T3
  specifies for a lost reply. Read the returned thread and check its outcome
  even if it already ended. If the result is still unknown, preserve the
  reservation, count it against the worker cap and end the cycle. Never mint
  a second request ID to recover a reservation. Count each recovery call
  against the cycle's launch cap.
- **Release a rejected launch.** If T3 explicitly confirms the request was
  rejected before creating a thread, record the issue, request ID, time, and
  failure reason and clear `pending_launch` in the same confirmed ledger
  write. This applies to the initial call and to a replay. Skip that issue
  for the rest of the cycle with reason `launch rejected` and count the call
  toward the per-cycle launch cap. Continue with other eligible work if the
  ordinary abort conditions permit it. A timeout, transport error, or other
  unconfirmed result keeps the reservation for recovery with the same ID.
- **Track stall nudges by run outcome.** Persist `stall_nudge` with the exact
  send arguments, including `clientRequestId`, before a normal step 2 nudge.
  [Configure the thread](dispatcher.md#worker-model-routing), then send.
  Add the returned run ID after T3 acknowledges the send. Reuse the saved
  request ID if the reply was lost and the quota gate permits ordinary sends.
  If T3 explicitly confirms it rejected the request before starting or
  queuing a run, record the failure and clear the reservation in one write.
  Keep the worker active and leave the stall-nudge allowance available for a
  later cycle.
  Before retrying or marking the worker stalled, read the recorded run outcome.
  For a legacy `nudged_at` without a run ID, read the worker's T3 history and
  restore the matching `stall_nudge.run_id` if the nudge can be identified.
  If a successful history read finds no match, clear the orphan timestamp
  and use the ordinary step 2 rules to determine whether a nudge is due. If
  that read fails, leave the state intact and use the T3 failure path.
  Set `nudged_at` once it starts or produces output. A queued or unknown run
  keeps its reservation and worker slot. For a verified never-started failure,
  record the failure in `dispatch_cycles`, then clear both `stall_nudge` and
  any `nudged_at` associated with that run. A nudge that failed in the previous
  cycle can be retried in this cycle if the outage gate permits one. The
  never-started failure does not advance the worker toward a stalled outcome.
- **Lost-update check.** Keep the last confirmed comment body and `updatedAt`.
  Before each write, read the comment again and stop if either differs from
  that baseline. After each successful PATCH, read the comment back. Confirm
  the body matches the intended write and refresh both baseline values before
  continuing. The next cycle resumes from the confirmed record and applies
  the outage gate before recovering a pending launch. The host lock
  serializes runner writes. The cutover
  procedure stops runner writes before June edits the record.
- **Size bound.** GitHub caps a comment body at 65,536 characters. `skipped`
  holds only the latest cycle's skips. Serialize it as a compact JSON array
  with one group per reason, for example
  `[{"reason":"already merged","issues":[41,53]}]`. Include each skipped issue
  number once, with the reason that excluded it. Use the fixed reasons from
  the queue rules and omit titles, free-form detail, and links from this
  array. The verified PR link remains in the matching current or archived
  `finished` entry. With this format the issue numbers still fit when both
  milestone reads approach their caps. Accept older per-issue lists on read
  and compact them on write. `failures` keeps the 20 newest entries.
  `finished` keeps every `abandoned` entry and any
  `merged` entry whose issue is open or whose closure cannot be confirmed.
  It keeps `merged` entries for confirmed closed issues for 14 days. It keeps `stalled` entries while the issue is open, and for at least 14 days. The weekly attempt count reads both, and a run after a stall is a relaunch. If the
  new body is still over 60,000 characters, the runner drops `merged` entries
  for confirmed closed issues oldest first, but none that finished in the last seven days. In live mode, when the current
  state exceeds 50,000 characters, move retained finished entries to archive
  comments of at most 30,000 characters each until the state fits. Post the
  archive and confirm it by reading it back before pruning those entries from
  the current comment. Keep the latest `skipped` list in current state. If the
  current write would exceed 60,000 characters after compaction, or a required
  GitHub read or write fails, launch nothing further and end silently.
- **Finished history.** Archive comments contain only finished entries in a
  fenced JSON array under the heading `Factory dispatcher finished history`.
  The runner reads all pages of these comments on #8236 before computing queue
  skips. Require `rjmurillo` as author and an unedited, valid body on every
  archive comment. If any required history cannot be read or trusted, end
  the cycle without launches or ledger writes. Combine archived and current
  results. Repeated copies after an interrupted move count as one
  entry. For eligibility, any verified merge counts, and the latest abandoned
  attempt determines the abandon skip. An abandoned entry with unknown time
  keeps the issue skipped if the runner cannot determine that a later attempt
  superseded it.
- **Out of every queue.** The issue is closed as not planned. All factory
  queues read open issues only, so no runner picks the ledger up as work.
  Comments and edits on a closed issue still work.

Read and write commands:

Run this command in an interactive terminal for the entire cycle. A busy lock
exits with code 75. The process holds the lock until it receives `release` or
its input closes.

```bash
python3 -u -c '
import fcntl
import os
import sys

path = f"/tmp/ai-agents-factory-dispatcher-8236-{os.getuid()}.lock"
with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+") as lock:
    try:
        fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit(75)
    os.utime(lock.fileno(), None)
    print("locked")
    for line in sys.stdin:
        request = line.strip()
        if request == "release":
            break
        if request:
            print(f"locked {request}")
'
```

```bash
# Read: author, last editor, updatedAt, and body of the state comment.
gh api graphql -f query='query { node(id: "IC_kwDOQoWRls8AAAAB1HAC5g") {
  ... on IssueComment { author { login } editor { login } updatedAt body } } }' \
  --jq .data.node

# Write: build the new body in a temp file, then replace the comment in one call.
gh api -X PATCH repos/rjmurillo/ai-agents/issues/comments/7859077862 \
  -F body=@"$STATE_BODY_FILE"

# Abandon skip rule: when was the issue body last edited?
gh api graphql -f query='query { repository(owner: "rjmurillo", name: "ai-agents") {
  issue(number: 1234) { lastEditedAt } } }' --jq .data.repository.issue.lastEditedAt
```

Record shape (`factory-dispatcher-state/v1`):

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
  "pending_launch": null,
  "quota_outage": null,
  "dispatch_cycles": [],
  "quota_reports": [],
  "blocked_human_reports": [],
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
- `config` and `config_changes` hold the [config version](#config-version). An
  older record without them has no pin yet.

## Config version

The dispatcher config is the set of checked-in files that a cycle reads as its
rules: the [charter](../director.md), the [protocol](../protocol.md), the
[standing rulings](../threads.md), this folder, and `router.yaml`,
[`QUOTA.md`](../router/QUOTA.md) and [`ANALYSIS.md`](../router/ANALYSIS.md) in
`router/`. Its version is the last commit on the
first-parent line of `main` that changed one of them. A `*.schema.json` file is
not a rule. A change on `main` takes effect at the next cycle, never inside a
running one.

Pin the version in the working copy of the state, before the write that claims
the cycle, so one write stores both. Run it from a checkout of the fetched
`origin/main`. If the script is missing, update the checkout first:

```bash
git fetch origin main
uv run python scripts/factory/dispatcher_state.py pin --state-file "$STATE_FILE" --cycle "$CYCLE_ID"
git show "<commit from the output>:.project-toolkit/factory/dispatcher/dispatcher.md"
```

- `STATE_FILE` is the state JSON, or a file with the whole ledger comment body.
  The command keeps the text around the `json` block.
- `CYCLE_ID` is the new `last_cycle.run` for the T3 runner and the `cycle`
  number for June's local job. The same ID keeps its pin, so an interrupted
  cycle that resumes ends under the version it started with. A new ID takes the
  current version.
- Read every definition at the `commit` in the output, also when you read an
  older copy to get here.
- When the version differs from the last pinned one, the command adds a
  `config_changes` row: `cycle`, `at`, `from`, `to`, and the `issues` with an
  active worker or a pending launch. It keeps the 20 newest rows.
- An observe-only run writes no ledger. Add `--dry-run`, and put the commit and
  the version in the task receipt.
- If the command fails, do not launch, steer or merge anything. Without a saved
  pin, a cycle that resumes can change version. Correct the record as the
  message says, and pin again. If it still fails, record the failure and end
  the cycle. On the T3 runner, an invalid record follows the trust check: stop,
  and report it in the task receipt.

Copy `config.version` to `config_version` in each new `pending_launch`, then to
the worker entry, then to the finished entry. The finished entry also keeps the
worker's `thread_id` and `launch_base_sha`. The version says which rules
launched a worker. It does not freeze them: each cycle applies its own pinned
rules, while [saved routes](dispatcher.md#saved-routes) and saved request
arguments stay as they are.

### Check the state record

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

## T3 runner bindings

The [factory director](../director.md) invokes this dispatch policy. Its T3
task reads [the factory protocol](../protocol.md), `dispatcher.md`, and this
whole README from `origin/main` at the start of every cycle.
Use the T3 bindings below for reads in every director cycle, including the
first observation and the live trial. This includes native T3 tools, the
paginated queue read, and the GitHub ledger and archives. The director charter
controls which writes and worker actions each mode permits. See the dispatcher's
[worker model routing](dispatcher.md#worker-model-routing) for live dispatch.

| Body names | T3 task uses |
|---|---|
| T3 relay client `client.py call-tool --name <tool>` | The native T3 tools in the run's session: `t3_thread_read`, `t3_thread_send`, `t3_thread_launch`, `t3_thread_list`, `t3_thread_configure` |
| `gh` CLI working as rjmurillo | Same: `gh` on the workstation, logged in as `rjmurillo` |
| `gh issue list ... --milestone <m> --state open` (body step 3) | The same command with `--limit 1000`. Without it `gh` returns only 30 issues, and Future held 188 open issues on 2026-12-19, so the oldest issues in a tier would never be seen. If the command returns 1000 rows, treat the queue read as incomplete and stop queue-dependent actions. Include the failure in the cycle receipt and record it in state only when the cycle may write dispatch state. |
| Queue skips (body step 3) | Read current and archived finished entries for the merge and abandon skips. Also skip any issue whose number has a verified `merged` entry, including merges that step 2 recorded in the current cycle. In live dispatch, record the issue number under `already merged` in the ledger's compact skip list. The finished entry holds the PR link. A PR can merge while the issue stays open. |
| Quota outage mode | Use the [quota outage state](#quota-outage-state) to track worker slots, canaries, and reports across live cycles. |
| State file on June's VM | The state comment on issue #8236 (section State) |
| "Report to the main chat" | The director records every cycle in its task thread. A live dispatch cycle adds event lines only for the events under [Reporting rule](#reporting-rule). |
| ai-agents project id | `7060a95c-73e3-4abb-864a-2a55212cf633` |
| richard-work environment id | `fd1091de-31c6-4c0c-a9ad-aae3ac750b40` |

| Task setting | Value |
|---|---|
| Scheduled task id | `scheduled-task:command:mcp:cdbf4457-cb96-4ed0-841a-9d40e6171418:schedule-task:factory-dispatcher-create-20261219` |
| Title | Factory director cycle |
| Schedule | Interval, 1,800,000 ms (30 minutes) |
| Thread | Not bound to the thread that created it. The first run makes the task thread; later runs share it, each in a fresh session. |

The task prompt holds a pointer to the director charter, which points here
for dispatch. It holds no copy of the body. If `git fetch` fails, a required
read fails, or this README has no "T3 runner bindings", "State", or
"Cutover" section, the director reports the missing evidence in its task
thread and stops before operational actions. It never falls back to the
body's own bindings (June's state file).

The schedule was created disabled as the standalone dispatcher on 2026-12-19.
The director replaces that schedule's prompt before its first run.

## Cutover

The director charter governs the initial read-only cycle and live trial.
For the director handoff, June follows that charter through the point where
both runners are drained, then applies the state import and readback in
steps 3 and 4 below.

The dispatcher ledger stays in `observe-only` before cutover. In the
director's initial or ordinary observation, the director reads without
claiming the ledger and reports in the task thread. After June verifies the
first observation, a valid June-authorized live trial is the only pre-cutover
exception to read-only behavior. It may
claim and update `director_trial` under the lock and ownership rules and
settle only the threads named in the grant. It may not launch workers, send
nudges or canaries, or set `mode` to `live`. The local job retains dispatch
until June verifies the observation, live trial, permitted route, and quota
evidence named by the charter.

Cutover steps:

1. June verifies the first observation using the director task receipt. She
   verifies the live trial using its receipt and the corresponding
   `director_trial` record on #8236. The observation makes no ledger writes.
2. June pauses the T3 task and waits for its bound thread to have no active or
   queued run. Keep the T3 task paused and leave manual runs idle until step 4.
   Then June disables her local job and waits for any local cycle to finish.
3. June reads the current trusted T3 record and uses its complete
   `factory-dispatcher-state/v1` document as the template. Keep the schema,
   cycle count, last clean cycle, and fields the import does not touch.
   Translate the local records into the T3 fields, then replace comment
   `7859077862` as `rjmurillo` with the validated, fenced JSON document.

   - Populate `active_workers` with the issue number, thread ID, launch time,
     PR number if known, and `launch_base_sha`, `attempts`, `quota_route` and `fallback_route` when recorded. Import the
     `stall_nudge` record separately from the spent timestamp. Preserve every recorded nudge run ID, including
     queued runs and runs whose status is unknown, with any available request
     arguments. The first live cycle reconciles that run before sending a
     new nudge. Import `nudged_at` only when the same run is verified to have
     started or produced output. If a send has no run ID, import its pending
     request only when the exact arguments and `clientRequestId` are available
     for recovery. An unmatched timestamp on its own is omitted.
   - Populate `finished` with issue numbers, outcomes, evidence links, and
     `abandoned_at`, `finished_at`, `pr` and `attempts` when known. Keep abandons with unknown time so the T3
     runner can continue to skip those issues. Archive retained history under
     the state size bound above if it does not fit in the current comment.
   - Populate `skipped` with issue numbers grouped by reason in the compact
     format above. If the local runner
     is in a quota outage, carry over its outage state, parked worker IDs,
     and any known canary run ID using the quota outage fields below.
   - Import every pending launch with its saved arguments and request ID.
     Preserve any train entries, grant arguments and run IDs, incidents and
     promotions already present. Reconcile outstanding actions before granting
     a slot. Workers with legacy merge authority must finish before admission.
   - Set `mode` to `live`, put June's name and time in `cutover`, and clear
     `observed_workers` and `would_launch`. Validate the whole record against
     the state contract before posting it.
4. June reads back the exact comment as the T3 runner does and verifies its
   author, editor, schema, live mode, imported IDs, and worker and attempt counts.
   Keep the task paused if validation fails. Re-enable it after validation
   passes.

The state comment edit in step 3 is the cutover message. A chat message to the
task thread does not change the mode: each run starts a fresh session that
cannot prove who sent a message, and the mode lives only in the state record.

The next T3 cycle reads `mode: live` and runs the full body, including
launches and the reporting rule.

## Quota outage state

Apply the [factory protocol's quota outage rule](../protocol.md#quota-outage-mode)
before dispatcher step 2 in live cycles and re-evaluate as final outcomes
arrive. Keep the last two cycles' launch, nudge and train grant run IDs and outcomes in
`dispatch_cycles`. Check T3 run status and activity before classifying a
failure. Require at least one of those actions in each cycle. An empty cycle
or a run with an unknown outcome supplies no outage evidence. Check the
failure type before applying the normal stall rule. Workers with a
never-started nudge keep their slots and may supply another nudge result in
the next cycle while the runner tests for an outage. A cleared `stall_nudge`
entry does not erase the failure from `dispatch_cycles`.

When the rule triggers, persist `quota_outage` with the entry time, parked
worker IDs, and canary run ID when available. Keep parked workers in
`active_workers`. Choose the first parked worker in the ledger's existing
order and record each cycle's canary request and returned run ID. Every
outage cycle checks prior canary runs for a non-null `startedAt` before
handling workers. Send at most one canary when none has started. A failed
canary leaves the workers parked. A started canary ends the outage and counts
as its worker's recovery resume. Persist a stable `t3_thread_send` request ID
before nudging each worker still parked. Reuse it if a
reply or write is lost, and record the confirmed run ID before advancing to
the next worker. Use the same rule for the per-cycle canary request. After all
recovery nudges are confirmed, clear the outage and old failure evidence
before normal dispatch. Skip ordinary stall nudges for workers resumed in
this cycle. Observe-only cycles never enter outage mode or send
canaries.

While `quota_outage` is set, keep any `pending_launch` untouched. It still
uses a worker slot and its issue is ineligible for new picks. The canary and
recovery nudges, with their configure calls, are the only T3 worker mutations in this mode. Replay the
pending launch only after the outage has cleared and worker recovery has
finished.

In the same state PATCH that records an outage entry or recovery, add its
report to `quota_reports` with a unique transition ID and evidence link.
Include the ID in the final report line. Before repeating a pending report,
check the dispatcher task thread for a completed final message with that ID. Remove
confirmed reports from the outbox. If the message history cannot be verified,
keep the report pending until a later cycle can confirm it.

## Reporting rule

In live dispatch, add one line per event with the repo, issue title, outcome,
and PR or evidence link. Dispatch event lines cover the following:

- A worker PR merged.
- An attempt was abandoned.
- A worker meets the [lights-out escalation test](../protocol.md#lights-out-escalation).
  Include the hard-block proof in the report to June.
- The provider enters or leaves quota outage mode. Report once per transition,
  with the T3 evidence link and transition ID.
- A queue issue carries a valid `blocked:human` label under the [protocol rule](../protocol.md#the-blockedhuman-label)
  and has no `blocked_human_reports` entry, or its `last_reported_at` is 24 hours old.
  First check the task thread for a completed final message with that issue's line, newer than any
  `last_reported_at`. If one exists, record its time and send nothing. The next ledger write sets the times.

Record the compact receipt required by the director charter in the task
thread after every cycle, including observations, trials, and live dispatch
with no reportable event. Include evidence for any required read that failed.
