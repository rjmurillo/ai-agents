# ADR Debate Log 2: ADR-135, local hooks are fast feedback and CI is the gate

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-135-debate-log.md`, closed by consensus
- **Outcome**: Consensus in round 2. Two seats voted Accept, four voted Disagree-and-Commit, none voted Block. Every P0 and P1 was applied or declined with a reason below.
- **Final Status**: accepted, unchanged for ADR-135
- **Claims ledger**: `.project-toolkit/critique/ADR-135-amendment-2027-01-01-claims-ledger.md`
- **Panel**: architect, critic, independent-thinker, security, analyst, high-level-advisor. The change touches executable enforcement, so the full panel ran.
- **Limit of this review**: the session that wrote the records also ran the debate. Each seat ran in its own context, read the working tree, and returned its review as text. Round 2 continued the context of round 1. One seat, the independent-thinker, ran the `cli-e2e` tests on the host. No seat saw a CI run.

## Scope

The owner directed on 2027-01-01 that local git hooks are a fast feedback loop and that CI is the authoritative gate. ADR-135 holds the rule. The other records carry short dated pointers:

| Record | Change |
|---|---|
| ADR-135 | Amendment 2027-01-01: the division of labor, the local-only exceptions, and the CI owner of each removed job |
| ADR-049 | The local gate before each pull request becomes the CI job `pre-pr-gates` |
| ADR-054 | Semgrep moves from pre-push to CI |
| ADR-066, ADR-073 | The pre-push runs that they name move to CI |
| ADR-071 | The CLI end-to-end tests move to the CI job `cli-e2e` |
| ADR-086 | The hook roster points to ADR-135 |
| ADR-104 | The pre-commit target and the exceptions to rule 3 |
| ADR-134 | The worker pool runs in CI, and its time limit no longer grows with host load |

## Round 1 (2027-01-01)

| Seat | Vote | P0 |
|---|---|---|
| architect | Disagree-and-Commit | 0 |
| security | Disagree-and-Commit | 0 |
| critic | Block | 1 |
| analyst | Block | 1 |
| independent-thinker | Block | 1 |
| high-level-advisor | Block | 1 |

| Finding | Priority | Change |
|---|---|---|
| ADR-049 still required a local gate before each pull request | P0 | A dated amendment stands directly above its Decision |
| `cli-e2e` needed a Claude login. Four tests failed without one | P0 | A local API and a local GitHub server answer the real CLI. ADR-071 and ADR-135 say what that does not prove |
| The merge condition still said 39 gates | P1 | It says 128 gates and names the three new jobs |
| Dependency audits were called blocking | P1 | The table says that they report and do not block |
| The list of local-only jobs was incomplete | P1 | `commit-message-policy` and `workflow-local-run` have their own entries |
| "Staged files only" was too wide | P1 | The memory checks are named as an exception |
| `workflow-local-run` also ran workflows that a pull request runs | P1 | The code now counts a `branches` filter that names `main` as covered |
| ADR-066 and ADR-073 had no note | P1 | Both have a dated note |
| The record hid the missed 5 second target | P1 | Both medians and the host load are under Consequences |
| ADR-134 lost an evidence table | P1 | The table is back, with a dated amendment after it |
| An attribute could hide a secret from the commit scan | P1 | The scan reads each file as text and refuses a merge of more than two parents |
| A pull request can weaken its own check | P1 | Decision 4 states the limit |
| A pushed secret is public before CI scans it | P1 | Consequences says to revoke first |
| "Reads no credential" was false | P1 | The text says "no model credential" and names the read-only token |

Declined:

- Remove `python-type-check` from pre-push (critic, high-level-advisor). The direction puts fast incremental type checks in the local column. Both seats accepted this in round 2.
- Remove `workflow-local-run` (critic). CI cannot prove a workflow that no pull request runs. The direction permits a local check that CI does not run when the pull request says why. The pull request must name this as a departure from "never run locally".
- Move the two older ADR-104 amendments to a successor record (architect). ADR-135 records the deferral.

## Round 2 (2027-01-01)

| Seat | Vote | P0 | P1 |
|---|---|---|---|
| independent-thinker | Accept | 0 | 0 |
| security | Accept | 0 | 0 |
| architect | Disagree-and-Commit | 0 | 1 |
| high-level-advisor | Disagree-and-Commit | 0 | 1 |
| analyst | Disagree-and-Commit | 0 | 3 |
| critic | Disagree-and-Commit | 0 | 0 |

| Finding | Priority | Seat | Change |
|---|---|---|---|
| Two advisory reporters were missing from the local-only list | P1 | architect, high-level-advisor | ADR-135 Decision 6 names them |
| The review marker is a trailer on a commit, not clone state | P1 | analyst | It has its own entry, with the reason that CI does not check it |
| Three exceptions to ADR-104 rule 3 end, not four | P1 | analyst | ADR-104 and ADR-135 give the right count |
| `context-output-check` has no file filter | P1 | analyst | Decision 2 names it |
| The index rows of ADR-049 and ADR-054 still named a local gate | P2 | architect, high-level-advisor, analyst | The first Decision sentence of each record changed, and the index follows |
| Exceptions for a secret stay under the control of the pull request | P2 | security | Decision 4 says so, and says that no rule enforces the review |
| ADR-134 said that CI runs the gates serially | P2 | architect | It names `--jobs 4` |
| A job with its own `if:` can run in neither place | P2 | independent-thinker | Decision 6 states the gap |

These edits came after the round 2 votes. They correct statements and change no gate, so no new round ran and no seat voted on the new text.

## Moved citations (2027-01-02)

The edits below change line numbers, and ADR-101 gets one ignore marker. No decision, status, or sentence changes.

| Record | Old citation | New citation |
|---|---|---|
| ADR-101 | round 11 account with seven line numbers | unchanged, with an ignore marker: the account is dated |
| ADR-102, three places | lines 2546 to 2547 of `git_hook_policy.py` | 2548 to 2549 |
| ADR-104 | lines 1066 to 1070 of `pytest.yml` | 1075 to 1079 |
| ADR-106 | lines 115 to 117 of `lefthook.yml` | 159 to 161 |
| ADR-116, two places | line 122 of `lefthook.yml` | 166 |

A script compared each old file at `bdf0a8c548` (2027-01-01) with the new file and found the same text at the new lines. `citation_reverse_pass.py` checks the result. No seat voted on these edits.

## Stale row in ADR-104 (2027-01-02)

The row `pre-pr-validation` of the gap table in ADR-104 said that some gates have no CI job. ADR-135 already says that `pre-pr-gates` runs them. The row now agrees with ADR-135. The branch review found it. No decision changed and no seat voted on the text.

## Corrections from the branch review (2027-01-02)

The branch review at `ae540a823c` (2027-01-02) found text that the code did not support. No seat voted on these edits, and the direction did not change.

- ADR-135: `pre-pr-gates` runs 126 gates, not 128. `Spec Contradiction Check` and `Active Plan Closeout Advisory` need a GitHub login, which the job does not have. The first skips without one, and a skip fails that job. The second looked at nothing and stayed green. Both are advisory, and both are now on demand.
- ADR-135: Decision 5 names the seven gates that run only on demand. The revert path names the files that the CI jobs need. Two old triggers about a push are marked as replaced.
- ADR-071: one Copilot case runs in CI, in `smoke-copilot`. The text said that none does.

Round 2 of the same review ran at `31d322ba3a` (2027-01-02) and changed one sentence of ADR-135. The path that restores only the hooks leaves out the `pre-pr-validation` job, because the code that let it skip the gates of CI is gone. The `hook-replay` job went back to 10 minutes, so ADR-104 needs no exemption. Two rows of the claims ledger now hold the counts 126, nine, and 87.

On 2027-01-01 the 5 second limit of `context-output-check` stopped a commit of this branch at a load of 38, with no finding. The check used 0.8 seconds of processor time and took 4.9 to 6.4 seconds in three reruns. The limit is now 30 seconds, and ADR-135 says so. `pytest.yml` runs the complete check and blocks on it. No decision changed and no seat voted on the text.

## Recorded dissent

- The critic wants the owner to see in the pull request that `workflow-local-run` departs from the direction.
- The architect, the analyst, the high-level-advisor, and the critic point to the merge condition in the Status of ADR-135. No seat has seen `cli-e2e` pass on a GitHub runner.
- The security seat notes that reading a change to the scanner depends on a reviewer, and that no required approval enforces it.

## Strategic review

- **Chesterton's Fence**: pass. ADR-135 names the CI owner of each removed job, and each amended record keeps its old reason.
- **Path dependence**: pass. One revert restores the hook jobs.
- **Core against context**: not applicable.
- **Second-system effect**: pass. CI replays the one list in `lefthook.yml` instead of a second list.

**Verdict**: APPROVED, with the merge condition above.
