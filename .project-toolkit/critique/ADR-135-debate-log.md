# ADR Debate Log: ADR-135, whole-tree gates run in CI

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: none
- **Outcome**: Consensus in round 2. Two seats voted Accept, four voted Disagree-and-Commit, none voted Block. No P0 in either round. Every P1 was applied or declined with a reason below.
- **Final Status**: accepted. This review set it.
- **Claims ledger**: `.project-toolkit/critique/ADR-135-claims-ledger.md`
- **ADR**: `.project-toolkit/architecture/ADR-135-whole-tree-gates-run-in-ci.md`
- **Also covered**: one table row in `.project-toolkit/architecture/ADR-104-gate-tier-placement-and-budgets.md`. The `pre-pr-validation` row points to ADR-135. No rule of ADR-104 changes. One line citation into `pytest.yml` changed too. That edit came after round 2 and changes a number only, so no seat voted on it.
- **Panel**: architect, critic, independent-thinker, security, analyst, high-level-advisor. The change touches executable enforcement, so the full panel ran.
- **Limit of this review**: the session that wrote the record also ran the debate. Each seat ran in its own context on the `sonnet` model, read the working tree, and returned its review as text. Round 2 continued the context of round 1. No seat ran the tests or a CI job.

## Scope

The owner asked on 2027-01-01 for cheaper pushes, because CPU on the host limits the factory and CI already runs the tests. The record moves 40 more whole-tree gates of `pre_pr.py` from the pre-push hook to CI, adds the job `pre-pr-gates`, removes two hook jobs, and shortens the load wait to 10 seconds.

## Round 1 (2027-01-01)

| Seat | Vote | P0 |
|---|---|---|
| architect | Disagree-and-Commit | 0 |
| critic | Disagree-and-Commit | 0 |
| independent-thinker | Disagree-and-Commit | 0 |
| security | Disagree-and-Commit | 0 |
| analyst | Disagree-and-Commit | 0 |
| high-level-advisor | Disagree-and-Commit | 0 |

| Finding | Change |
|---|---|
| The CI job would run with one worker, because the setup action writes `SKIP_AUTOFIX=0` | The setup step passes `skip-autofix: '1'`, and a test pins it |
| "CI enforces 39 gates on every pull request" was too wide | The text names pull requests into `main` and the merge group, and the two gates that only warn. The gap of a stacked pull request is under Negative |
| Decision 1 had no limit | A gate moves when it reads the whole tree and costs more than 1 CPU second |
| The text on the ADR-104 successor record was false | Status says that this record does not do that move |
| The ADR-104 row hid the CI gap | The row states it, and Status names the two old statements |
| "No CI job runs the gates that stay" was false | "Some gates that stay have no CI job" |
| "All 134 gates passed" was too strong | "No gate failed" |
| The failed owner run on a loaded host was missing | It is in Trade-offs and in the ledger |
| The re-evaluation trigger at 5 minutes passes the 210 second pool limit | The trigger is 150 seconds |
| The 10 second wait has no measurement | The text calls it a judgment, and a trigger watches it |
| Two gates gained `already_run_by` and the record did not say so | Decision 7 |
| `Index Line Endings` was missing | Decision 2 |
| The direct `pre_pr.py` run of the lanes and the 300 second wait of `heavy_turn.py` still cost time | Under Negative. This record changes the hook only |
| Two gates can print `[SKIP]` without a typed result | Decision 4 |

Declined:

- `persist-credentials: false` on the new job. The sibling jobs use the same checkout with a read-only token, so a change belongs to all of them.
- A separate owner for Correction Eval Cases. Decision 2 now says "no single job already owned". One owner job keeps one local command.
- A job summary with the names of the failed gates. The log already ends with that list.

## Round 2 (2027-01-01)

| Seat | Vote | P0 | P1 |
|---|---|---|---|
| security | Accept | 0 | 0 |
| high-level-advisor | Accept | 0 | 0 |
| architect | Disagree-and-Commit | 0 | 1 |
| critic | Disagree-and-Commit | 0 | 1 |
| independent-thinker | Disagree-and-Commit | 0 | 1 |
| analyst | Disagree-and-Commit | 0 | 1 |

| Finding | Seat | Change |
|---|---|---|
| Decision 4 gave a false cause for the two untyped skips. They print when their directories are absent, not when git or a base ref is missing | architect, critic, independent-thinker | Decision 4 gives the real cause |
| No CI run showed the 39 gates yet, and the record did not make that run a condition | analyst | Status makes it a condition of the merge |

## Recorded dissent

- The analyst committed on the condition in Status: a CI run of `pre-pr-gates` shows all 39 gates, no SKIP, and a time inside 210 seconds. The ledger records the result of that run.
- The independent-thinker noted that two of the 48 skips had no name in round 2. The ledger now names them: `validate_spec_contradiction` and `validate_review_marker`.

## Strategic review

- **Chesterton's Fence**: pass. The record gives the commits and the reason for each local job.
- **Path dependence**: pass. One revert restores the hook, and one registry value moves one gate back.
- **Core against context**: not applicable.
- **Second-system effect**: pass. The change uses the existing `ci_owned_by` field and the existing runner.

**Verdict**: APPROVED, with the merge condition above.

## Correction after the debate (2027-01-01)

A later refactor gave the 39 rows of `pre-pr-gates` a short form, `_CI_Gate`, and moved the pinned names to `test_pre_pr_ci_owned_gates.py`. The code review found that two parts of the record then named the wrong file: the table of dependent components and the revert path. Both now name the right one. The revert path also names the one step that differs for `Index Line Endings`, which has its own owner. The decision, its gates and its consequences did not change, so no new round was needed.

The branch review of the same day added clarity and changed no gate: Decision 1 names its scope (gates of `pre_pr.py`) and the ADR-104 test that it replaces, the three fast-stage jobs that stay are listed, the catch rate of the moved gates is stated as unknown, both CPU figures say how they were measured, and two triggers say who counts them. The scope line changes one statement of this log: for the gates of `pre_pr.py`, Decision 1 does replace the ADR-104 test of 2026-11-27. A reduced panel read this text: the architect accepted it, and the critic disagreed and committed, with one false sentence about the fast-stage jobs. That sentence is corrected.

## Measured effect replaces the single runs (2027-01-01)

The record stated its saving from single runs. The protocol for measured-effect claims (`ai-agents-external-claims`, 2027-01-01) needs at least 5 paired trials per arm. Five pairs of the whole hook now give the figures under Consequences, with their intervals and limits. The single runs stay in Context as the place of the cost, and the two rows of the alternatives table no longer state a saving. The ledger holds the protocol and each run. It also records the CI run that the merge condition asks for. The decision and its gates did not change, so no new round was needed. The architect and the critic read the new text at `a6d1fe896f` (2027-01-01), and both voted Accept. Each asked for one P2 change: Decision 6 still named 32 seconds from a removed single run. It now names the range of the trials. The critic also asked for plainer labels on the single runs in the ledger, and the ledger has them.
