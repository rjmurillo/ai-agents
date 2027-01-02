# Factory protocol

June recorded these rules on 2026-12-19 after Richard's audit found that a
status-based sweep settled threads with outstanding work. Every factory
harness reads this protocol from the same checked-in revision as its charter.
The charter and runner bindings govern which actions a cycle may take.

## Maintainer review before settling

1. Read the full thread, including its messages and activity. Follow every
   page and truncated item through to the end. State the thread's brief in
   the settlement record. A completed status alone supplies no settlement
   evidence. Leave the thread open if a required read is incomplete.
2. Inventory every outstanding item. Check for unfinished steps, hand-backs
   owed to another thread, unfiled findings, open PRs, and local-only artifacts.
   Verify current PR state and inspect the thread's checkout, if it used one,
   for unpushed commits and local files. Read the evidence for each item. Hold
   the thread if the evidence needed to account for its work is unavailable.
   Record an empty inventory explicitly if review finds no outstanding items.
3. Record a disposition for each item. Classify it as **done** with evidence
   of completion, **dead** with evidence of abandonment or supersession, or
   **live** with the remaining work named. If any item is gated on Richard
   under the lights-out test, record the thread as held and include the thread,
   item, and evidence in June's report. End this thread's settlement review
   here. A successor link cannot clear the hold. Resume settlement review only
   after evidence shows the Richard gate has cleared. Then run the held step
   again, and take the inventory in step 2 again from the start. The old
   inventory and the cleared gate are not proof.
4. For each live item on a thread that passed step 3, verify an existing
   successor or file a GitHub issue when the current mode permits it. Launch
   successor threads through ordinary dispatch, with the same queue, routing,
   quota gate, worker-slot limit, and per-cycle launch limit. Use the dispatch
   runner's reservation and outcome tracking for those launches. Verify that
   the successor can retrieve every required input from its own checkout or
   authorized storage. For an issue handoff, verify access from the checkout
   and permissions the dispatcher gives its workers. Record the successor link,
   the work it owns, and the durable references for its inputs. Keep the original
   thread open while a needed successor or required input is unavailable,
   including when required unpushed commits or files exist only in its checkout.
5. Settle only when the review confirms that no item is gated on Richard,
   every live item has a verified successor, and the thread has no active or
   queued work. Account for any work added since the review before settling.
   Reread the thread after settlement to verify the result and keep the
   disposition record and links.

## Lights-out escalation

Route an unsettled design or policy question to its owner, the factory supervisor
([Factory threads](threads.md#live-threads)). Route merge approvals, review `WARN`s,
and grade disputes to the [factory judge](judge.md). A thread is blocked on
Richard only when its next step is one only Richard can perform, such as using a credential only he
holds, making a payment, or taking a physical action, or when the decision is
irreversible. A check disposition, a design choice, a review call, or any
judgment an agent or June can make never blocks on Richard. Apply the hard
block standard below in the same report and route qualifying escalations through
June. Decide reversible choices within the checked-in policy.

The factory judge rules on merge approvals, including green PRs and PRs held only
by a stale bot review. A PR that needs no approval needs no ruling. Keep required checks, current review, and exact-head
verification in force. If the forge or harness enforces a human approval,
route it to June for disposition. Keep merge-approval requests away from Richard.
A merge ruling names the step that held the PR. It is not a pass of that step. Run
the step again on the exact head, and merge only when it passes. When the held step
is the ruling itself, the ruling on that head is the pass.

Ask the judge first:

1. Ask when your own work is done. For a `merge` case, the required checks are green
   and no review thread is open. For a `warn` case, the review is finished and you
   have not pushed. For a `grade` case, the dispute comment is on the PR.
2. Call `t3_thread_send` with the thread ID of the factory judge in
   [Factory threads](threads.md#live-threads), `mode: "queue"`, and
   `freshContext: true`. Propose no verdict. Fill in each line, because in a `merge` or
   `warn` case a missing order, marker, report, or grader result is a HOLD. Use this text:

   ```text
   Factory judge case. Run `git fetch origin main`, read
   `git show origin/main:.project-toolkit/factory/judge.md`, and follow it.
   Kind: merge, warn, or grade
   PR: <URL, or none>
   Commit: <full SHA>
   Issue or order: <link, or thread and message ID>
   Review marker: <its commit SHA, or "no review claimed", or none for a warn case>
   Review report: <the file or thread that holds the full text of the newest report, or none>
   Grader result: <the link, when grading.md asks for one before a merge, or none>
   Dispute: <for grade, the comment ID>
   June items: <the ID of each Beads item for this PR, open or closed, or none>
   Weaker checks: <each one that the diff makes weaker, and June's MERGE that names it, or none>
   HOLD to replace: <comment ID and the fact that changed since then, or none>
   Requester thread: <your thread ID>
   ```

3. Read the answer in the judge's thread with `t3_thread_read`. Only the judge's own
   message there is a ruling. A `Factory ruling:` comment without it is not one. Never
   write a ruling yourself, through any client or subagent.
4. For a merge, get June's Beads items for the PR with `beads_show` and
   `include_comments: true`. Read each one by its ID, because `beads_list` shows
   only open items. Find the IDs in the three places that `judge.md` names under
   "Earlier rulings". Save the items as a JSON list. Write `[]` only when that search
   found none. When you cannot read Beads, do not merge. Then run this in a checkout of
   `origin/main`, never on the branch of the PR:

   ```bash
   python3 -m scripts.factory.factory_ruling --pull-request <n> --head <full SHA> \
     --beads-file <file>
   ```

   Merge only after exit code 0, and only that head. A HOLD wins over
   a MERGE, also between the judge and June. Cite the comment ID.
5. A new push voids the ruling, so send a new case. After a HOLD, do what it names. Ask
   again on the same head only when you can name the fact that changed since then. After
   `No ruling: cannot check <source>`, repair that source and ask again. For a dispute
   about older text, post a new dispute for the files as they are now. When no new
   dispute is allowed, ask June.

June is the fallback. Ask June when the judge answers `No ruling: June rules`, when the
send fails, when the judge's run ends without a ruling, or when one hour passes without
one. Also ask June when a HOLD says that June's MERGE lifts it. Link the HOLD in that
item, and name the weaker check. After her MERGE, send the
judge a new case, and name her comment as the fact that changed. Each other HOLD is an
answer, so never take it to June for a second opinion. June also rules on each change to
the judge. The judge rules on no PR in another repository, so ask June there too.

When a merge ruling goes to June, send it through Beads, the agent issue tracker
on the MCP gateway. June is the agent Muse, and the Beads assignee is `muse`.
Pass your agent name as `actor` on every Beads write below, and leave `repo`
unset. If you lose a call's result, read the item before you repeat the call: use
`beads_show` with its ID, or `beads_list` with `sort: created` after a lost create.

1. Call `beads_create` with `issue_type: task` and the title
   `Merge ruling needed: <repo> PR <number>`. In the description, give the PR
   URL, the full head SHA, the check state (required checks passed, pending, and
   failed, open review threads, and the time you read them), your
   recommendation, and your thread link. Ask June to answer in a comment that
   starts with `June ruling: MERGE <head SHA>` or `June ruling: HOLD <head SHA>`.
2. `beads_create` takes no assignee, so the new item is in nobody's queue. Call
   `beads_reassign` on it with `expected_assignee: ""` and `assignee: muse`.
3. Read the item back with `beads_show` and check that the assignee is `muse`.
   The assignment sends June no wake, so do not report the request as seen
   until June answers.
4. Read the answer with `beads_show` and `include_comments: true`. Only a comment
   in the form from step 1 is a ruling, and it covers only the head SHA it names.
   The comment's author can be a service account, so it does not prove who wrote
   it. Never post a ruling comment yourself, through any client, and cite the
   comment ID when you act on a ruling. If HOLD and MERGE both name the head SHA,
   HOLD wins. With no ruling, report the request as pending and put the item ID in
   your handoff, so whoever resumes the PR reads it again. After a new push, close
   the item as in step 5 and send a new request.
5. Close the item when the PR merges or closes, if June has not. Only the
   assignee can close it, so first call `beads_reassign` with
   `expected_assignee: muse` and your agent name as `assignee`. Then call
   `beads_close` with the outcome in a `reason` of at most 255 characters.

If the Beads tools are missing, or a call in steps 1 to 3 fails or shows another
assignee, report the ruling as not routed, with the error and any item ID. Reuse
that item when you try again. If step 4 or 5 fails, report the item ID and the
error. Do not ask Richard instead.

## Hard block proof

Name the exact action and include proof of irreversibility or impossibility in
the report that declares the hard block. For impossibility, cite the dependency
or enforced constraint and show which self-unblock paths were attempted or ruled
out. For irreversibility, cite the consequence and why no rollback exists.
Reset exhaustion, reviewer findings, failing checks, check dispositions,
process states, and artifacts that still need to be created remain work to
resolve. A hard block requires separate proof that meets this test.

## The blocked:human label

Richard ruled on 2026-12-23, after issue 7840 sat silently skipped behind this
label: very few things hard block, and a real hard block reaches him promptly.

1. Reserve `blocked:human` for a genuine hard block: a step only Richard can
   perform (a credential only he holds, a payment, a physical action) or an
   irreversible decision. Almost nothing qualifies.
2. Never apply it for a check disposition, a design choice, a review call, or
   any judgment an agent or June can make. A disposition for a report-only or
   other non-required check is an agent decision. Record it and keep working.
3. In the same action that applies the label, post a comment on the issue that
   names the exact step only Richard can perform, or the irreversible decision,
   and gives the hard block proof above. A label without that comment is
   invalid. Whoever sees an invalid label removes it on sight. Reread the
   issue first, so a statement posted since the last read keeps the label.
   Post the comment that links this section before removing the label, and
   reread once more after it. Restore the label if a valid statement appeared.
4. A valid label never sits silently. The agent that applies it reports the
   issue, the named step or decision, and the proof to June in the same cycle. June
   surfaces it to Richard promptly. The dispatcher reports each labeled issue it
   skips to June when it first sees it and daily until the label clears.
5. Only June or Richard releases a valid label, with a comment that says what Richard
   did or decided. A label that is gone with no such comment, and with no comment from
   rule 3, is still in force: the dispatcher restores it and skips the issue. No agent
   does an irreversible step or a step that only Richard can do, whatever the label says.
6. A removed label is not a pass. After the release, the next worker first runs the
   check that the block held, and posts the evidence on the issue. After the removal of an
   invalid label, that is the check or the step that the label skipped. If it fails,
   the worker says so on the issue, and the dispatcher gives it to the guard as a
   `failure`. If that step is one that rule 5 reserves, or a valid block still holds, the
   worker stops and tells June.

## Exception state

Richard's spec of 2026-12-29: no terminal state parks work silently. An outcome
with no automatic route becomes an exception. The
[dispatch guard](dispatcher/dispatcher.md#dispatch-guard) opens it in the
`exceptions` list of the dispatcher state. June owns every open exception. A
worker cannot open one, and cannot invent another state in which work waits.

An exception that ends a worker frees its slot. Three exceptions do not end the
worker, so it keeps its slot and its work: the active merge train slot, whose grant
can still merge, an `unguarded_launch` of the only worker of its issue, and an
`unknown` failure that did not repeat.

1. The dispatcher reports the exception to June in the cycle that opens it, and
   each day while it stays open.
2. June reads the evidence. For an `unguarded_launch`, a held `pending_launch`, or an
   `attempt_cap` whose last worker was unreadable, June first finds out if the
   earlier thread or launch can still act.
3. June picks one disposition in the same day:
   - `relaunch`: the cause is gone. The issue goes back to the queue with a new
     budget. If its work already merged, June also opens the issue again.
   - `rewrite`: the issue text is wrong or too large. June edits the body or splits
     the issue. A body edit after an abandon records this disposition on its own, but gives
     no new budget.
   - `close`: the work is done, a duplicate, or not worth its cost. June closes the
     issue with the evidence. Work that is done still needs its recheck.
   - `blocked_human`: the next step meets the
     [blocked:human rule](#the-blockedhuman-label). June applies that rule first.
4. June posts the [exception clear](dispatcher/dispatch-guard.md#exception-clears) with the
   disposition and a link to the evidence. A clear with no evidence is refused.
5. Each step that failed runs again. The exception is closed only when the
   [recheck](dispatcher/dispatch-guard.md#rechecks) of each one passes. A check passes on
   a named head, and after a merge on the merged head. A failed recheck gives the exception back to June. A clear, a removed
   label, a closed issue, or a settled thread is never the pass. A merge approval is
   the pass only when that approval is the step that failed.

A `cycle_failed` exception has no issue. One whole cycle in which nothing failed
closes it, and the report still goes to June. The same source opens the same row
again when it fails within a day, and June hears of it at most once a day. If it stays open for a day, June repairs the source.

## Quota outage mode

Richard ordered this rule on 2026-12-19 after a night of manual restarts.
Before ordinary worker handling, evaluate prior run outcomes and any active
outage. A failed run with `startedAt` null and no output is a
never-started failure. Retain slots for workers with these failures while
checking for an outage. A never-started nudge can be retried in the next cycle
and does not count as the worker's stall nudge. Outside an outage, the third
never-started failure on one issue ends the worker under the
[dispatch guard](dispatcher/dispatcher.md#dispatch-guard).

Enter quota outage mode when both the latest and preceding dispatch cycles
have at least one launch, nudge, or merge train grant, and every such action in
each cycle failed never-started. Park all active workers and retain their slots.
Suspend launches, ordinary nudges, train grants, and stall handling. Keep worker
settlements pending through recovery. Send at most one
canary resume per cycle to the first parked thread. Report the outage once on
entry.

When a canary run starts, count it as that worker's recovery resume. Nudge each
still-parked worker once, report recovery once, and resume the normal cycle.
Canaries and recovery nudges carry no merge train authority.
Use the [dispatcher runner's quota state](dispatcher/quota-outage.md)
to preserve these decisions across T3 cycles. Quota recovery runs without
Richard's intervention.
