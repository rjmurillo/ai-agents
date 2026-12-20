# Factory issue dispatcher

Factory issue dispatcher for rjmurillo/ai-agents. This job is the heartbeat of the lights-out factory: it works a milestone-ordered queue of issues, dispatches worker threads, and tracks each attempt to a merge or an evidenced abandon. Richard ordered this on 2026-12-18. Queue design (Richard, 2026-12-18): milestones are worked in order, the current release milestone first and Future after it; inside a milestone, issues are worked in priority order, and cost is aligned to priority rather than ranked separately.

Tools: gh CLI (works as rjmurillo) for GitHub state; the T3 relay client at ~/workspace/custom-connectors/custom.t3coderelay-hermes/bin/client.py (call-tool --name <tool> --arguments-file <json>) for thread work. State file: ~/workspace/goals/hermes-orchestrator-experiment/hidden_files/factory-dispatcher-state.json (create it on first run; every write is temp file plus atomic rename). ai-agents project id 7060a95c-73e3-4abb-864a-2a55212cf633, richard-work environment id fd1091de-31c6-4c0c-a9ad-aae3ac750b40.

Read the [factory protocol](../protocol.md) from the same checked-in revision
at the start of every cycle. Apply its maintainer review before any thread
settlement and its proof rules before declaring a hard block. Recording a
finished or stalled attempt in state does not settle its thread.
Point each worker brief to `.project-toolkit/factory/protocol.md` in its
checkout and tell the worker to read it before acting.

Each cycle:

1. Read the state file. It records active workers (issue number, thread id, launch time, PR number when known), finished attempts (merged, abandoned, with evidence links), and skipped issues with reasons.
2. Check active workers first. Read each active thread with t3_thread_read. If its PR merged at the recorded head, move the issue to finished (merged). If the thread ended without a merge and without an abandon report, nudge it once with t3_thread_send naming where it stopped; if it is still inactive at the next cycle, record it as stalled and free its slot. If a worker waits on a decision it can make itself from its brief, direct it to decide; workers never prompt Richard.
3. Pull the queue in milestone order: first the v0.7.0 milestone (gh issue list --repo rjmurillo/ai-agents --milestone "v0.7.0" --state open). When the current milestone has no eligible issues left, fall through to the next milestone in order, which today is Future (gh issue list --repo rjmurillo/ai-agents --milestone "Future" --state open). Work one milestone at a time: never pull from a later milestone while an earlier one still has eligible issues. Skip, recording the reason in state: issues labeled friction (the self-improvement loop thread owns those), issues labeled blocked:human, issues with an open blocked-by dependency (read the issue's native dependency relationships, not comments), issues already owned by an active worker or another live T3 thread, and issues recorded as abandoned whose body has not changed since the abandon.
4. Capacity: at most 6 active workers, at most 2 new launches per cycle. Pick in priority order inside the active milestone: priority:P0 before priority:P1 before priority:P2 before priority:P3 before unlabeled, then oldest issue number within a tier. Priority is the only sort key; do not re-rank a tier by measured cost, because cost is expressed through the priority label.
5. Launch each pick with t3_thread_launch (worktree from origin/main, modelSelection codex / gpt-6.2-sol / reasoningEffort high). Worker brief, verbatim structure: title "Factory: issue <n> <issue title>"; body states the issue number and title, then: autoplan the fix first; implement it; run the repo's relevant tests and the eval that covers the changed behavior, recording the before number on the base commit and the after number on the change; hill-climb by iterating while the metric improves, and stop after 2 consecutive iterations with no improvement; open the PR with the before and after numbers in its body; carry the PR to a verified merge at the exact head SHA under the full-send rules (no admin bypass, no weakened CI). If the work proves wrong or the metric cannot improve, abandon: post the evidence and the numbers on the issue as a comment, close the PR unmerged, and report the abandon in the final message. Express prerequisites and blockers with GitHub's native facilities (issue dependencies, sub-issues, labels). Decide reversible choices within the brief and record them in the PR. Route unresolved choices to June under the factory protocol.
6. Write the updated state file. Report to the main chat only when a PR merged, an attempt was abandoned, or a worker meets the protocol's [lights-out escalation test](../protocol.md#lights-out-escalation). Include the proof in the escalation report to June. One line per event: repo, issue title, outcome, and the PR or evidence link. Quota outage and recovery reports follow the protocol below.
7. Abort conditions: if no milestone in the order has eligible issues and no active workers remain, end silently. If the T3 relay is unreachable, record the failure and its time in the state file, launch nothing, and end silently. If gh fails, same handling.

## Proactive quota routing

Before reserving an ordinary launch, read June's configured policy for the
worker class and this harness if she has activated one for the runner. Run
the live quota recommendation from [the router contract](../router/QUOTA.md)
against the latest provider samples. Use June's account, model identifier,
provider instance and effort binding for the selected route. If no route has
verified headroom, defer the launch to June and keep the issue queued. Retain
the selection in the launch reservation so retries use the same route. The
existing worker selection is the default while the runner has no active
quota policy.

## Quota outage mode

Apply [quota outage mode](../protocol.md#quota-outage-mode) before step 2.
Its handling takes precedence over steps 2 through 5.

## Runner note

The paths and the state location in the body (the T3 relay client path, the state file path, and "the main chat") are per-runner bindings. The runner that reads this file sets them. The body names June's VM paths because June's local job ran it first. The T3 scheduled task's bindings are in [README.md](README.md), sections "T3 runner bindings", "State", and "Cutover". Change the instructions in the checked-in definitions through a reviewed PR. Runners read those definitions each cycle.
