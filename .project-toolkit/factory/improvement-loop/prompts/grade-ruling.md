# Grade ruling

`Run Python Tests` is red when its job `Grade with the base tests (blocking)` is red. That job
runs the base text of each touched test against the PR. When such a test fails, only the
factory judge, or June as the fallback, can accept the test edit. The docstring of `scripts/grading/__main__.py`
describes the job and its exit codes.

Never write a `grade-ruling` comment, also not through a subagent. Never weaken, skip, or remove
a test to get a green grade.

Run this when the job is red, and act on its `state`:

```bash
uv run python scripts/factory/improvement_loop.py grade-state --pull-request <number>
```

`other_red` names the other red checks. They are normal red checks: fix them in `ship.md` step 4,
also while the PR waits for a ruling. Take "Wait" only when the other checks finished and
`other_red` is empty.

`files` names each disputed file with its digest. In the states `waiting`, `accepted`, and
`refused`, read the `digests` field of the run record in the log of the red job. The digests match
when `files` has each of these files with the same digest. A file that is only in `files` does not
matter. When they do not match, or the log has no run record, the dispute is for an older text, and
so is its ruling: act as for `undisputed`. One exception: in the state `waiting` with
`disputes_without_acceptance` at 2, count digests that differ as a match. No third dispute is
possible, so the PR waits for the ruling. A log with no run record stays `undisputed`.

- `none` or `running`: no ruling is due. Go on in `ship.md`.
- `undisputed`: read the log of the job.
  - It ended with exit 2, 3, or 4, or with no record: there is nothing to rule on. Treat
    it as a normal red check, and after exit 3 or a stopped job run the job again.
  - It ended with exit 1 and names each file with its reasons. When a base test fails because
    the change is wrong, repair the code. This is a normal fix round. Only when the fix needs a
    different test, take "Ask for the ruling" below.
- `waiting`: post no second dispute. When no Beads item exists for this dispute, do step 3 of
  "Ask for the ruling". When `ruling` is not null, its verdict is unknown: tell its
  writer, in the judge's thread or in June's Beads item, that it must be `accept` or `reject`. Then take "Wait" below.
- `accepted` or `refused` by the judge while June's item for this dispute is open: first close that
  item, because the job reads only the last ruling. Only its assignee can close it, so follow step 5
  of June's route in `.project-toolkit/factory/protocol.md`. Then take the state below.
- `accepted`: run the failed job again with the `github` skill (`rerun_failed_jobs.py
  --pull-request <number>`). Then go on in `ship.md` step 4.
- `refused`: the test edit is not allowed. When the fix can work with the base test, restore the
  test and repair the code. This is a normal fix round. When it cannot, close the PR with
  a comment that links the ruling, mark the finding attempted (`ship.md`), and go to record
  with outcome `no-pr`.

## Ask for the ruling

`disputes_without_acceptance` is at most 1 here. At 2, act as for `refused`.

1. Pass the claim check in `prompts/claim-check.md`. When it fails, stop and end the run with no
   record.
2. Post the dispute comment that the job printed as a new PR comment
   (`post_issue_comment.py --issue <PR number>`). Its first line stays first. Put your agent
   name in `worker` and one reason for each edit in `reason`. Never edit it: an edited
   dispute does not count.
3. Ask the factory judge for a `grade` ruling, as "Lights-out escalation" in
   `.project-toolkit/factory/protocol.md` describes. Send one request for each dispute. When the
   judge's thread already holds a request for this dispute, and it is less than one hour old,
   take step 4. A request for another PR or dispute does not count. When the send
   fails, the judge answers `No ruling: June rules`, or an hour passes with no ruling, send the
   judge no second request. Ask June through Beads, as the same section describes. That section
   also says what to do after `No ruling: cannot check <source>`. Use the title
   `Grade ruling needed: <repo> PR <number>`. Give the PR URL, the head
   SHA, the link of the dispute, and the disputed files. Ask June to post the ruling comment
   that the job printed on the PR: the job reads no other answer. State facts, and propose no
   verdict. Create one item for each dispute.
4. Take "Wait".

## Wait

A wait uses none of the 3 fix rounds. Leave the PR open and watched, and end the turn.

Append no record for the wait, also not for a live check that this run measured. The abort streak
leaves out a claim that expires while the last dispute from its window has no ruling. So the record
that ends the wait counts once. A claim whose ruling came before the expiry still counts.

A comment on the PR wakes this thread: run `grade-state` again. When it is still `waiting`,
`other_red` is empty, and the digests match, end the turn. One exception: when the judge
answered `No ruling: June rules`, or the request for this dispute is more than one hour old, and no Beads item
exists for this dispute, ask June first, as step 3 of "Ask for the ruling" describes. In every other case follow the three `claim_active`
bullets of `intake.md` step 2 before you change the PR. The claim can be over by then, and
without one this run can record nothing. A run that finds no context finds the PR in the same
step.

When this run records later, list in `live_checked` only the entries that a fresh `ledger` read
still has in `pending_live_checks`.
