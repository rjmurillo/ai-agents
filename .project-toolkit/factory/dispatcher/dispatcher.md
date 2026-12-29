# Factory issue dispatcher

Factory issue dispatcher for rjmurillo/ai-agents. This job is the heartbeat of the lights-out factory: it works a milestone-ordered queue of issues, dispatches worker threads, and tracks each attempt to a merge or an evidenced abandon. Richard ordered this on 2026-12-18. Queue design (Richard, 2026-12-18): milestones are worked in order, the current release milestone first and Future after it; inside a milestone, issues are worked in priority order, and cost is aligned to priority rather than ranked separately.

Tools: gh CLI (works as rjmurillo) for GitHub state; the T3 relay client at ~/workspace/custom-connectors/custom.t3coderelay-hermes/bin/client.py (call-tool --name <tool> --arguments-file <json>) for thread work. State file: ~/workspace/goals/hermes-orchestrator-experiment/hidden_files/factory-dispatcher-state.json (create it on first run; every write is temp file plus atomic rename). ai-agents project id 7060a95c-73e3-4abb-864a-2a55212cf633, richard-work environment id fd1091de-31c6-4c0c-a9ad-aae3ac750b40.

Read the [factory protocol](../protocol.md) from the same checked-in revision
at the start of every cycle. Apply its maintainer review before any thread
settlement and its proof rules before declaring a hard block. Recording a
finished or stalled attempt in state does not settle its thread.
Point each worker brief to `.project-toolkit/factory/protocol.md` in its
checkout and tell the worker to read it before acting.

The pinned launch, train, and tier rules take effect for the director after
the [cutover](README.md#cutover), with verified live ownership in the trusted
ledger. Until then, June's local dispatcher launches from `origin/main` with
the class pick from [worker model routing](#worker-model-routing) or its
configured quota route. Its worker brief uses the preparation below with
relevant tests and the covering eval, then gives each worker full-send merge
ownership. Carry the legacy launch and merge authority through recovery.

Each cycle:

1. Read the state file. It records active workers (issue number, thread id, launch time, PR number when known), finished attempts (merged, abandoned, with evidence links), and skipped issues with reasons.
2. Check active workers first. Read each active thread with `t3_thread_read`.
   Then run the [dispatch guard](#dispatch-guard) on what you read, and follow its
   decisions. A thread that you cannot read is a fact for the guard, never a
   reason to wait. The guard frees the slot, picks the route, and holds the counts.
   Verify any merge at its recorded head before moving it to finished. A worker
   that ended with a valid, open handoff awaits the train and remains active.
   If its PR closes unmerged before admission, confirm the worker has no
   active or queued work and no valid open replacement handoff. Then remove
   the waiting entry and release the worker slot.
   Give the guard an `ended` event for each worker that ended: `abandoned` for a
   documented abandon, otherwise `stalled` with the closed PR as evidence, so the
   issue can be picked again. Only the guard writes the finished entry and frees
   the slot.
   If the last run of any active worker, a train grant included, never started
   or ended on a provider error, and no fallback run of that
   worker started, apply the [OpenAI fallback](#openai-fallback) and skip the
   stall handling below for that worker.
   For a worker that ended without a handoff, merge or abandon report, send one stall
   nudge naming where it stopped. Configure the idle thread to its
   [saved route](#saved-routes) before the send. If still inactive at the cycle after a stall nudge, give
   the guard an `ended` event with the outcome `stalled`. If a worker waits on a decision it can
   make from its brief, direct it to decide. Workers never prompt Richard.
   Record each worker run that started, and close the count of each finished
   attempt, under [attempts per merged PR](#attempts-per-merged-pr).
   Apply the [retry budget](#retry-budget) to every call in the cycle.
   If the `last_cycle` that you read before you claimed the ledger has a start time
   and no finish time, report `cycle_failed` with the source `last_cycle`. Read each issue that has an open exception, and give an
   `issue_closed` event for each closed one. Read June's
   [exception clears](README.md#exception-clears), and give each one as a `clear`.
3. Pull the queue in milestone order: first the v0.7.0 milestone (gh issue list --repo rjmurillo/ai-agents --milestone "v0.7.0" --state open). When the current milestone has no eligible issues left, fall through to the next milestone in order, which today is Future (gh issue list --repo rjmurillo/ai-agents --milestone "Future" --state open). Work one milestone at a time: never pull from a later milestone while an earlier one still has eligible issues. Skip, recording the reason in state: issues labeled friction (the self-improvement loop thread owns those), issues labeled blocked:human that carry a valid statement under the protocol's [blocked:human rule](../protocol.md#the-blockedhuman-label) (report each one to June, see step 6), issues with an open blocked-by dependency (read the issue's native dependency relationships, not comments), issues already owned by an active worker or another live T3 thread, and issues with an open exception other than `abandoned`, which June owns. A thread that the guard ended is not live. An abandoned issue is not a skip: give it to the guard as a `pick` with its body edit time. The guard launches it after a body edit and gives it to June otherwise. A blocked:human label is invalid unless a comment names a step that meets the protocol test (a step only Richard can perform, or an irreversible decision, with hard block proof). A check disposition, design choice, review call, or agent or June judgment never meets it. For an invalid label, reread the issue in the same cycle. If it is still invalid, post a comment that links the rule, then remove the label with `set_issue_labels.py --owner rjmurillo --repo ai-agents --issue <n> --remove-labels blocked:human`. Reread the comments once more. If a valid statement appeared, restore the label and skip the issue (`set_issue_labels.py --owner rjmurillo --repo ai-agents --issue <n> --labels blocked:human`). Otherwise apply the other skip conditions above; an issue that passes them is eligible.
4. Capacity: at most 6 active workers, at most 2 new launches per cycle. Pick in priority order inside the active milestone: priority:P0 before priority:P1 before priority:P2 before priority:P3 before unlabeled, then oldest issue number within a tier. Priority is the only sort key; do not re-rank a tier by measured cost, because cost is expressed through the priority label.
5. Give each candidate to the [dispatch guard](#dispatch-guard) as a `pick`.
   Launch an issue only on the decision `launch`, and store the new state before
   the launch. This holds before and after cutover. After cutover, resolve the cycle's fetched `origin/main` to its full commit
   SHA. Use `t3_thread_launch` with `workspaceStrategy.type: worktree`, that SHA as
   `workspaceStrategy.baseRef`, and `startFromOrigin: false`. Use the
   [class pick](#worker-model-routing) as the worker's model selection. Persist the SHA, exact launch arguments and
   `clientRequestId` before launch. If the response is lost, replay the same
   arguments and request ID, even after `main` moves. The checkout host must
   have the pinned commit. If it cannot resolve the commit, defer the launch
   and fetch that object on the checkout host before retrying.
6. Write the updated state file. Report to the main chat only when a PR merged, an attempt was abandoned, a worker meets the protocol's [lights-out escalation test](../protocol.md#lights-out-escalation), the queue holds a valid blocked:human issue, or the guard lists an exception under `reports`. Send June one line for each listed exception with its `id`, issue, name, and evidence, then record the confirmed message as a `reported` event. Read every open blocked:human issue in every milestone each cycle (`list_issues.py --owner rjmurillo --repo ai-agents --label blocked:human --state open --limit 1000 --output-format json`), even while an earlier milestone has work. Report a valid one to June, with the named step or decision, when it has no `blocked_human_reports` entry or its `last_reported_at` is 24 hours old. Before reporting, read the dispatcher task thread for a completed final message that carries that issue's line and is newer than `last_reported_at` (any age when there is no entry). If one exists, take its time and report nothing new. Otherwise report it. Set `last_reported_at`, and `first_reported_at` on the first report, from the confirmed message in the next ledger write. Never skip one silently. Include the proof in the escalation report to June. One line per event: repo, issue title, outcome, and the PR or evidence link. Quota outage and recovery reports follow the protocol below.
7. Abort conditions: if no milestone in the order has eligible issues and no active workers remain, end silently, unless step 6 owes June a blocked:human report or an exception report. If the T3 relay is unreachable, run the guard with `relay_ok` false, launch nothing, and report the failed cycle to June. If `gh` fails, do the same with a `cycle_failed` event and the source `gh`. If the state cannot be read or written, or the cycle stops for any other reason, the final message of the run says `FAILED CYCLE`, the source, and the error class, without credentials or private paths. No failed cycle ends silently.

## Worker model routing

Richard set this routing on [2026-12-25 at about 10:35 CT](https://github.com/rjmurillo/ai-agents/issues/8500#issuecomment-8071281487):
workers start on Anthropic, and OpenAI is the fallback. It supersedes his ruling
from earlier that day, which made `codex / gpt-6.2-sol / reasoningEffort high` the
default. Every OpenAI worker start that day had failed about 10 minutes in with
no output.

| Class | Pick | Working loop |
| --- | --- | --- |
| Default | `claudeAgent / claude-opus-5-6 / effort high` | The [worker brief](#worker-brief) |
| Harder | `claudeAgent / claude-opus-5-6 / effort high` | The worker brief, which names the `sol-loop` skill as the working loop |
| OpenAI fallback | `codex / gpt-6.2-sol / reasoningEffort high` | The loop of the worker's class |

A task is harder when at least one of these is true:

- The issue carries `priority:P0` or `priority:P1`.
- It is a repeat attempt after a stall or a failed run.
- It is a takeover or modernize pickup of an existing PR.

Every other task takes the default pick.

Before any nudge, including a quota canary or recovery nudge, configure the
idle thread to its [saved route](#saved-routes) with `t3_thread_configure`. Then send the nudge.
A canary takes its route from the full outage rule below instead.
If the configure call fails, do not send the nudge in that cycle. Record a T3
failure and keep the worker active.

### OpenAI fallback

A provider failure is a route switch, never a park. It is a worker run that
failed to start, or that ended on a provider error such as a 429, a usage limit,
or no credits. The fallback pick is always on the other provider:

- For a route on Anthropic, it is the OpenAI fallback row above.
- For a route on OpenAI, it is the worker's class pick. A `quota_route` or a
  launch under the earlier ruling can put a worker there.

When one worker's run fails this way:

1. Record the failed run in `dispatch_cycles`. Save the switch as
   `fallback_route` in the [worker entry](README.md#state-contract): the
   fallback pick, the failed run ID, and the exact send arguments with a new
   `clientRequestId`. If the failed run was a stall nudge, clear `stall_nudge`
   and its `nudged_at` in the same write.
2. Configure the same thread to the fallback pick.
3. Send one nudge that names where the worker stopped. Do not launch a second
   thread for the issue. Add the returned run ID to `fallback_route`, and reuse
   the saved request ID if the reply was lost.

This nudge replaces the never-started retry, so send only one of them. If the
configure call fails, or the fallback run never starts, repeat steps 2 and 3 in the
next cycle that permits a nudge. Use a new request ID only after a verified
never-started run or a confirmed rejection. If the fallback run starts and then
ends on an error, the step 2 stall rules apply.

A provider failure is not a stall or a failed run. It does not make the task
harder, and its nudge does not spend the stall nudge. Switch a worker at most
once. The [dispatch guard](#dispatch-guard) still counts it: the third equal
failure on one issue ends the worker, outside a full outage.

**Merge train.** The worker in the active train slot gets no switch nudge. Do
step 1 without the send arguments, then step 2. The [merge train](#merge-train)
sends its next grant on the saved route, because a nudge never carries merge
authority. Before each grant, configure the thread to its saved route. Send no
grant in a cycle where that call fails, and repeat step 2 in the next cycle.

**Full outage.** An active [quota outage mode](../protocol.md#quota-outage-mode)
keeps precedence, and no switch starts while it parks the workers. Alternate the
canary by cycle, so that either provider can end the outage:

- First, the saved route without `fallback_route`. If this canary starts, clear
  the worker's `fallback_route`.
- Next, the fallback pick for the route of the first canary. If this canary
  starts, save the pick and the run ID as the worker's `fallback_route`.

Recovery nudges use saved routes. A worker whose run still fails then
switches in the normal way. A recovery nudge to a worker with a pending switch is
that switch nudge.

New launches still take their class pick or quota route. Leave a
`pending_launch` unchanged: a switch needs the thread ID of an active worker.

### Saved routes

When an active [quota policy](#proactive-quota-routing) selects the route for a
launch, that route replaces the class pick. Save it as `quota_route` in the
[worker entry](README.md#state-contract). Before a nudge, configure the thread to its
saved `fallback_route` first, then its `quota_route`, then its class pick: use
the first one that exists.

The `worker`, `worker_harder`, and `worker_fallback` rows in [router.yaml](../router/router.yaml)
carry the same picks. Change this section and those rows in the same PR.

## Worker brief

Title the thread `Factory: issue <n> <issue title>` and include the issue.

For a [harder task](#worker-model-routing), name the `sol-loop` skill in the
brief as the working loop. State in the brief that the Sol review is a SHOULD:
when OpenAI has no quota, the worker continues to its merge on a fresh
critic's review of the current head, with every open finding answered, under
the same exact-head gate. It does not wait, park, or ask because of the quota.

Autoplan first, implement, and run the tests and covering eval. Record the
before number at the launch base and the after number on the change. Iterate
while the metric improves and stop after two consecutive iterations without
improvement. Then do the [pre-PR self-review](#pre-pr-self-review). Open a PR
with the scores, changed surfaces, and evidence.

- **Before cutover.** The local worker refreshes its branch against `main`
  and owns integration and merge under the full-send exact-head gate.
- **After cutover.** Include the launch-base SHA and verify it before work.
  Work from that base through PR preparation. Include the verification tier
  and end the preparation run with the PR URL and full head SHA. Keep `main`
  out of the worker branch until admission. Keep auto-merge disabled. While
  waiting, handle actionable feedback and report a fresh head if it changes.
  Only the active worker integrates and merges under the full-send exact-head
  gate. No admin bypass or weakened CI.

**Retry budget.** Three identical failures of one call end the loop. Make no
fourth identical call. Identical means the same tool, target, and error, apart
from values that change on each try, such as a timestamp, an ID, or a duration.
Record each failure and its count in
`.project-toolkit/scratch/retry-budget.md`, and read the count before the first
call of a turn. The count survives a new turn and other calls in between. Only
a success, or a change that the error depends on, resets it: a code edit before
a test rerun, a repaired binding, or proof from a different call that an outage
cleared. A poll that reports pending is not a failure. Three is a ceiling: a
refusal ends the call at the first failure, and no exit goes around a denial.
After a write with an unknown result, read its target before you send the write
again. Then take one exit:

- **Change surface.** Get the same result through another permitted tool,
  script, or source, check it there, and name the dead route, its error, and
  the count in the PR or your report.
- **Abandon the step with evidence.** Record the call, the error, the count,
  and the surfaces tried on the PR or issue, without credentials or private
  paths. When neither takes a write, put them in your report. Continue the work
  that does not need the step. A required check that you abandon stays unproved
  and blocks the merge.

If the work proves wrong or the metric cannot improve, post the evidence and
numbers on the issue, close the PR unmerged, and report the abandon. Use
GitHub dependencies, sub-issues, or labels for blockers and prerequisites.
Decide reversible choices and record them in the PR. Route unresolved choices
to June under the factory protocol.

### Pre-PR self-review

Copy this step into every worker brief. After the last eval run and before the
PR opens, the worker reads its complete diff once against these classes. They
are the nine largest classes of accepted review findings in the 90-day corpus,
[`evals/review-feedback-90d/README.md`](../../../evals/review-feedback-90d/README.md#opportunities-by-theme),
largest first.

| Finding class | Try to break the lines the diff adds or changes |
| --- | --- |
| Documentation and code drift | Trace each sentence, count, path, flag, exit code, and example to the code that decides it. Look for two statements that disagree. |
| Unhandled input | Feed empty, missing, malformed, and non-UTF-8 input to each reader. Look for a traceback, a decode on a changed line whose handler catches only `OSError`, a failed read or lookup reported as empty, absent, or clean, and a value with a space or quote put into a command. |
| Parsing too narrow or broad | Write one real form each regex, glob, and parser misses, and one near miss it accepts. |
| Contract mismatch | Compare each caller with its callee: arguments, output format, return value, and exit code. Follow an edited command to its last argument. |
| Weak or vacuous tests | Break the behavior each new test names and ask whether the test fails. Look for a changed entry point that no test calls and a branch with no test. |
| State or ordering | Replay each path after a failure, a resume, and a second run. Look for stale or lost state. |
| Repository convention | Compare the diff with `AGENTS.md` and the `.claude/rules/` files for its paths. Look for a test that changes `sys.path` or `sys.modules` and never restores it, and a shipped file that points to a path its consumer does not get. |
| Sibling path missed | Search for each caller, twin function, flag, and entry point that needs the same change. |
| Platform portability | Run it on Windows in your head: text I/O with no encoding, a symlink with no skip, a POSIX-only path or command. |

When the code that decides a case is outside the diff, open it before you
judge. When you cannot open it, record the question in the PR body: a guess is
not a match. A match names a line and the case that breaks it. Fix each match
in the same run. When a fix changes behavior, run the relevant tests and the
covering eval again and record the new number. Leave a defect outside the diff
alone and name it in the PR body, except a vulnerability, which goes only where
`SECURITY.md` says. With no match left, open the PR. State in the PR body which
classes matched, or that none did.

## Retry budget

The retry budget in the [worker brief](#worker-brief) also binds each cycle's
own calls, but its count restarts with each cycle, because a cycle must see
that an outage cleared. After the third identical failure in a cycle, record
the call, the step, the count, and the routes tried as a [failure in
state](README.md#state-contract), without credentials or private paths. Then
use another permitted route, or continue the cycle without the step. Step 7
wins when T3 or `gh` is unreachable, and so does every rule in the
[README](README.md#state) that stops a cycle. These sends are not identical
retries: the first probe of a new cycle, a replay of a saved request ID after a
lost response, a nudge retry that the [README](README.md#state) permits after a
never-started run, and the quota outage canary.

This budget binds the calls of one cycle. The [dispatch guard](#dispatch-guard)
holds the count for each issue, and that count does not restart.

A friction filing that shows a factory run past the budget is a rule defect,
not a worker defect. June owns the fix: a reviewed PR that changes the wording
or the reach of this rule. A filing for the overrun names
`factory definition: .project-toolkit/factory/dispatcher/dispatcher.md` as its
fix target. A broken tool that the run also retried keeps its own target in
its own filing.

## Dispatch guard

Richard's spec of 2026-12-29 gives every worker outcome a route and every loop a
bound. A program holds both, so neither depends on the judgment of a worker or of
the runner. `scripts/factory/dispatch_guard.py` reads the state and what the cycle
found. It writes the next state and prints one decision for each fact.
[`routes.json`](routes.json) holds the limits and the route of each outcome.

Run it from the checked-in revision that this cycle reads:

```bash
python3 scripts/factory/dispatch_guard.py --state STATE.json --facts FACTS.json --out NEXT.json
```

Use the same `cycle` ID for each call in a cycle. The first call comes after step
2 reads the workers. The second comes in step 5, with one `pick` for each
candidate issue. Call it again for a failure or a report that comes later in the
cycle. A repeated call counts nothing twice. `--out` is the state to store. Store
it with the runner's own atomic write. The program keeps every field that it does
not own.

Exit 0 means that the decisions stand. Exit 2 means that the state or the facts
break the contract, and exit 3 means that a file did not open. On any other exit
than 0,
correct the facts and run it once more. If it fails again, launch and nudge
nothing in this cycle, and report a failed cycle to June under step 7.

Facts:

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
- `workers` needs one row for every active worker in the first call of a cycle. Set `readable` to false when
  `t3_thread_read` fails, whatever the error. `run_count` is the number of runs on
  the thread. `progress` is the newest work of that worker on GitHub: the pushed
  head SHA, or the link of its newest issue comment when it has no branch. Use
  null when it has none. Read it from GitHub, even when the thread is unreadable.
- `events` holds what happened since the last cycle:

| Kind | Fields | Use |
| --- | --- | --- |
| `ended` | `issue`, `thread_id`, `outcome`, `evidence` | A worker merged, abandoned, or stalled. A valid handoff is not an end. It can also hold `pr`, `head`, `step`, `pointer`, `finished_at`, `abandoned_at`, and `attempt_receipt`. |
| `failure` | `issue`, `thread_id`, `id`, `outcome`, `step`, `error` | One failed run, call, or required check. Leave out `thread_id` for a launch. `id` is its run, request, or check run ID. `step` is a stable name, such as the check name. `error` names the failing test, file, or line, not only the exit status. |
| `cycle_failed` | `source`, `error` | A read or write that the cycle needs failed. `source` is a short name, such as `gh`. |
| `issue_closed` | `issue` | An issue with an open exception closed. |
| `pick` | `issue`, `body_edited_at`, `abandoned_at` | A candidate from step 4. Give `abandoned_at` when an archived entry holds the last abandon. |
| `clear` | `id`, `by`, `disposition`, `evidence` | June closed an exception. Only June decides one. |
| `reported` | `id`, `at` | A confirmed message to June named the exception. |

A `failure` has one of these outcomes: `failed`, `never_started`,
`provider_failure`, `launch_rejected`, or `launch_unresolved`. Any word that the
program does not know goes to the exception state.

Routes:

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

Bounds, all in `routes.json`:

- **Worker attempts.** An issue gets `worker_attempts_per_issue` workers that end
  without a merge. The last one opens the `attempt_cap` exception. Only a `clear`
  from June or a merge restarts the count. A body edit or a reopen does not. This is
  not the run count in [attempts per merged PR](#attempts-per-merged-pr).
- **Same failure.** The same outcome, step, and error in `same_failure` separate
  runs ends the worker as `stalled`. The signature ignores times, IDs, and
  durations. The count belongs to the issue, so a new cycle or a fresh worker does
  not restart it. New work on GitHub removes only `never_started` and
  `provider_failure` from the count, because it shows that runs start again.
- **Unreadable worker.** After `unreadable_cycles` cycles the slot is free and the
  issue goes back to the queue. A good read or new work on GitHub restarts the
  count. When two or more workers are active and none is readable, one cause can
  hide them all. The guard then opens a failed cycle at once, and that cycle counts
  only toward the longer bound `all_unreadable_cycles`.
- **No handoff.** `runs_without_handoff` runs or `cycles_without_progress` cycles
  with no new work on GitHub end the worker and open an exception. A worker that
  waits for the train is exempt. The worker that holds the active train slot keeps
  it, and the exception goes to June.
- **Unresolved launch.** The third lost reply moves `pending_launch` into an
  exception. The queue continues, and that issue stays closed to new launches.

The guard counts cycles in which T3 answered, so an outage or a paused schedule
ends no worker. It ends no worker in quota outage mode. It never frees the active
train slot, and opens an exception instead. An event that names an earlier thread
never ends the worker that owns the issue now. A late `merged` from an ended thread
changes its finished entry to `merged`. An ended worker leaves
`active_workers` in the same write that opens its exception. If the runner removes
a worker without the guard, the guard still counts it as an attempt. If the state
holds two workers for one issue, the guard keeps the one that it knew. It ends the
other as `stalled` and opens an `unguarded_launch`.

## Merge train

After reconciling active workers and before launching new picks, process the
train in live mode under the existing dispatch ownership and outage rules.
Put ready workers in order of confirmed handoff, breaking ties by PR number.
Persist one active slot before admitting its worker. Only the front refreshes
against current `main`, verifies the resulting head, and merges. Later PRs
wait even when the front is waiting for CI or review. The slot spans cycles.

On admission, require live PR, target and head evidence before integration.
The front fetches `main` and integrates it once if needed, using a normal merge
and push on an already published branch. Reclassify the integrated diff and
verify the resulting head. If the PR head or target moves during verification,
discard the superseded merge evidence and repair inside the same slot. Recheck
current-target ancestry, required CI, reviews and mergeability immediately
before calling the exact-head merge. Read back the forge's merged state and
confirm the merge commit and change on the target before advancing. A failed
check keeps the front in place for repair. A non-factory merge can move the
target between the final read and merge call. Check the resulting merge's
first parent against the verified target SHA. On a mismatch, record the actual
merge and base, exclude it from the verified metering cohort, and run the
tier's verification on the landed change.
Release the slot after a verified merge, confirmed closure or documented
abandonment only when its grant can no longer run.

### Merge train state

- `merge_train.waiting` is an ordered list of confirmed handoffs. Each entry
  stores the issue, worker thread ID, PR number, full head SHA and ready time.
  Reconcile it against live PR state each cycle. Remove terminal or mismatched
  entries. A ready PR must be open and belong to the worker branch and target
  `main`. Save at most one entry per PR. A head change defers that entry until
  the worker's completed run provides fresh evidence for that head.
- `merge_train.active` is null or one entry from the front of that list. Save
  it under the cycle lock before sending the grant with T3 `mode: queue`.
  Keep the grant's exact arguments and request ID alongside it. Write back
  the acknowledged T3 run ID. On a lost reply, replay the same arguments and
  ID. On a proven rejection before queueing, record the rejection as a terminal
  grant attempt. Keep the slot reserved while its integration or merge
  outcome is unknown. When T3 confirms the old action cannot still run and
  GitHub confirms the PR is open and unmerged, continue the same slot with a
  newly persisted request when a repair is actionable or a pending gate clears.
  A regular stall nudge must never grant integration or
  free an active slot. Verify the merge receipt against GitHub before clearing
  the slot or writing a merged outcome.
- Before changing the integration branch and again before merging, the worker
  reads the trusted [dispatcher ledger](README.md#state) and checks the live
  cutover and active grant. Require the matching repository, PR, worker thread
  and acknowledged T3 run ID. If a matching reservation exists before the
  director records its acknowledgement, allow up to 60 seconds for the write
  and reread it before acting. If it still cannot be verified, end the grant
  without changing the branch and report the missing acknowledgement. A missing
  or different reservation leaves the worker waiting for a valid grant.
  The director reconciles uncertain acknowledgements.
- `tier_b_incidents` records verified breakages by surface, merge SHA, incident
  evidence and the UTC date when the breakage was first observed.
  `tier_a_promotions` records affected surface IDs and their incident evidence.
  Group each change by its owning component and use that same ID for later
  changes and breakages. Use the linked incident's PR and merge SHA and a
  verified regression report to count two distinct failures on one UTC date.
  Keep promotions across days and cycles. Keep only current-day unpromoted
  incidents in the live record once their evidence is durable in GitHub.
  Store a compact promotion per surface with links to the qualifying evidence.
  If coverage cannot be verified, use Tier A. Prerequisites for restoring
  Tier B belong in native GitHub state.
- Bind the metering receipt to the PR, exact merged head, worker run IDs and
  integration grant run ID. For a reporting window, count each verified merge
  once and join its started worker runs to live hub windows. Include attributed
  integration runs, and include producer input, output, cache-read and
  cache-write tokens once. Do not add a separate reasoning total. Report the
  dispatcher cycle cost separately when a cycle handles more than one PR and
  cannot be attributed to a single merge. Publish totals and coverage only,
  omitting account IDs and private request data.

Old records may omit `merge_train`, `tier_b_incidents`, and `tier_a_promotions`.
Treat them as empty only after verifying the applicable ledger and incident history. Let workers
under the old self-merge brief finish before admitting the first train entry.
Recover a legacy pending launch using its original saved arguments. Apply the
pinning rule to new reservations.

## Factory verification

Tier A runs the full conservative factory verification, including all relevant
repo tests, security and integration checks, review, and the covering eval.
Shared infrastructure, CI and hooks, security, schemas, public APIs, and
factory definitions are Tier A. Any Tier A path makes the whole PR Tier A.
Use both sides of a rename. Unclear ownership, impact, or coverage is Tier A.

Tier B applies to bounded surfaces with identified tests and a covering eval.
Run the changed-surface tests and the covering eval. Both tiers still require
the full GitHub-required CI and review on the actual merge head. Tier B only
scopes the factory's additional verification. See [ADR-101](../../architecture/ADR-101-enforcement-planes.md#amendment-2026-12-22).

Two distinct verified Tier B post-merge breakages on the same surface in one
UTC day return that surface to Tier A. Before admission, check failed `main`
check runs on recent Tier B merges and regression issues linked to those PRs.
Count a breakage only after matching the failure to the merged change and
surface. Deduplicate repeated reports and retain the first qualifying incident
across cycles. Persist the promotion and evidence before the next admission.
Apply it to queued changes on that surface and keep other surfaces on their
own tiers.

## Tokens per merged PR

Report tokens per exact-head verified factory merge with each cycle receipt
that has merge evidence. Join dispatcher and worker run IDs to hub request
windows using the [router attribution rules](../router/ANALYSIS.md#population-and-attribution).
Divide the sum of measured tokens by the count of those same measured merges.
Report the UTC window, measured token total, and count of measured and verified
merges. Label baseline and train cohorts by dispatcher definition SHA. Missing
metering is unknown. Use a covered-only ratio if some merges can be measured,
and mark the full-window ratio unavailable until coverage is complete.

## Attempts per merged PR

Tokens show what a merge cost. Attempts show how much of it was redone. An
attempt is one worker run that started. A run started when T3 shows a non-null
`startedAt` or output for it. A never-started run is not an attempt.

Append `{"run": "<T3 run ID>", "kind": "<kind>"}` to the worker's `attempts` in
the same state write that records the run as started. The kind is one of:

- `launch`: the first started run of a thread for an issue with no earlier finished
  entry, archived entries included.
- `relaunch`: the first started run of a thread for an issue that has one, such as a
  stalled or an abandoned attempt.
- `nudge`: each later started run that the dispatcher sent to the thread. That covers a
  stall nudge, a fallback switch, a quota canary, and a recovery nudge.

A [merge train](#merge-train) grant is not an attempt, because it integrates
finished work. Add each run ID once, so a resumed cycle cannot count a run
twice. When a worker finishes, for any outcome, first add each missing run
that counts as an attempt, so never a grant. Then copy its `attempts` unchanged
to the [finished entry](README.md#state-contract) and set `finished_at`. The
[dispatch guard](#dispatch-guard) makes that copy when you store the missing runs
on the worker before you give it the `ended` event. For an
abandon, `finished_at` equals `abandoned_at`.

A finished entry, with the fields that this count reads:

```json
{
  "issue": 1234,
  "outcome": "merged",
  "finished_at": "2026-12-28T01:00:00Z",
  "pr": 1250,
  "evidence": ["https://github.com/rjmurillo/ai-agents/pull/1250"],
  "attempts": [
    {"run": "<T3 run ID>", "kind": "launch"},
    {"run": "<T3 run ID>", "kind": "nudge"}
  ]
}
```

An entry from before the `attempts` field has no list. Keep it unchanged, never
rebuild the list from a guess, and read a missing list as unknown, not as zero.
A worker from before the field can still get a nudge. Record that nudge. A list
with no `launch` or `relaunch` is incomplete, so its count is a lower bound.

The attempts of an issue are the sum over its worker entry and its finished
entries, archived ones included. Report attempts per merged PR beside tokens per
merged PR in each cycle receipt that has merge evidence. Count the attempts on
every entry that finished in the window, abandoned and stalled ones included.
Divide by the PRs merged on those entries. The friction judge prints the seven-day
number on its [weekly queue health line](../../operations/friction-judge/README.md#health-line).

## Proactive quota routing

Before reserving an ordinary launch, read June's configured policy for the
worker class and this harness if she has activated one for the runner. Run
the live quota recommendation from [the router contract](../router/QUOTA.md)
against the latest provider samples. Use June's account, model identifier,
provider instance and effort binding for the selected route. If no route has
verified headroom, defer the launch to June and keep the issue queued. Retain
the selection in the launch reservation so retries use the same route. The
[class pick](#worker-model-routing) is the default while the runner has no
active quota policy.

## Quota outage mode

Apply [quota outage mode](../protocol.md#quota-outage-mode) before step 2.
Its handling takes precedence over steps 2 through 5. In each cycle that has
`quota_outage` set, run the [dispatch guard](#dispatch-guard) once before you clear
the outage. It then removes the failures that the outage caused from the counts.

## Runner note

The paths and the state location in the body (the T3 relay client path, the state file path, and "the main chat") are per-runner bindings. The runner that reads this file sets them. The body names June's VM paths because June's local job ran it first. The T3 scheduled task's bindings are in [README.md](README.md), sections "T3 runner bindings", "State", and "Cutover". Change the instructions in the checked-in definitions through a reviewed PR. Runners read those definitions each cycle.
