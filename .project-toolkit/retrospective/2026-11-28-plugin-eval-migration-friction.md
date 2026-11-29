# Friction log: plugin eval migration, PRs A, B, C1

Scope: PR A #7888 (merge 2bd2ddacd), PR B #7889 (merge 22abf9ef7), PR C1 #7891 (merge e1e9b557f, 2026-11-28T21:32:42Z). Observed facts unless marked INFERRED.

## Tooling

| # | Source | What happened | Cost | Workaround used |
|---|---|---|---|---|
| 1 | `merge_pr.py` direct merge | Refused on #7891: "base branch policy prohibits the merge". | One failed call, then a strategy change. | `--auto` pinned to the head SHA. |
| 2 | `edit_pr_body.py` | Rejected a body file in a dot directory. Not a defect: `scripts/github_core/body_file.py` `_refuse_hidden_component` exempts `.project-toolkit/scratch`; the body was elsewhere. | One failed call. | Copied the body into a `mktemp -d` dir. Next time use `.project-toolkit/scratch/`. |
| 3 | `get_pr_checks.py` vs T3 watcher | T3 reported "all 8 required checks passed on d648a95"; `get_pr_checks.py` reported RequiredState PENDING while `pytest (split-6)` reran. After merge, `get_pr_checks.py --required-only` lists 9 required checks, including the aggregate `Run Python Tests`, which waits on the split matrix. INFERRED: the T3 watcher counted 8 and missed that aggregate, so its "all passed" came early. T3 is outside this repo; not filed here. | Two status reads that disagree. | Trusted `get_pr_checks.py`. |
| 4 | `claude plugin eval` | Publishes to claude.ai by default. Results carry no served-model field and no variance figures. | `--no-publish` must be on every pass; served model and noise floor must be computed outside the tool. | Spec and ADR-057 item 5 own the noise floor; receipts record the model. |
| 5 | push-ref-policy | A change to `.github/workflows/validate-rule-activation-coverage.yml` (CRITICAL path) needed a security marker commit. | Extra commit and a push retry. | Added the marker commit. |

## Gates and ratchets

| # | Source | What happened | Workaround used |
|---|---|---|---|
| 6 | ADR size-cap ratchet | ADR-087 went from 70 to 71 over the cap. Baseline cannot be raised. | Moved the retracted-claim section verbatim to `.project-toolkit/analysis/adr-087-retracted-agent-path-claim.md`. ADR-087 is now at baseline (994 lines), so any later text must move detail out first. |
| 7 | Flaky test | `tests/eval/test_eval_controller.py::test_escaped_grandchild_cannot_stretch_the_timeout` (added by #7784) failed `pytest (split-6)` on #7891, then passed on rerun. Unrelated to C1. It held auto-merge until the rerun ended. | Rerun. Not filed. |

## Delegation

| # | Source | What happened | Cost |
|---|---|---|---|
| 8 | Model drift | PR A delegate asked for claude-sonnet-5-5; provider served gpt-6.2-sol. B and C1 served claude-sonnet-5-5. | Unpinned outcome despite a pinned request. |
| 9 | Wrong corpus | C1 delegate first counted the verdict corpus, not the D2 skill-scenario files. | Reconciliation pass; final 348 + 42 = 390. |
| 10 | Stall | C1 delegate went about 90 minutes after B merged without pushing. Coordinator escalated. | Coordinator round trip. |
| 11 | Review backlog | B reached 14 unresolved threads; C1 had 5 Devin threads (merge-base scoping, per-change attempt count, `startedAt` tie ordering, autoplan 1 to 5 scale mapping, run.py example). | Fix round per PR before merge. |

## Coordination and instructions

| # | Source | What happened |
|---|---|---|
| 12 | Conflicting directive | Coordinator asked for `gh pr merge 7889 --squash --match-head-commit`. AGENTS.md bans raw `gh`. Used `merge_pr.py --expected-head-sha`. |
| 13 | Handoff drift | `.project-toolkit/plans/active/plugin-eval-migration.md` on main: row B still shows "Delegated" (it merged as 22abf9ef7), and Next steps item 2 says "C1 rebases on main", which contradicts the coordinator order to merge main, never rebase. |
| 14 | Unreadable threads | `t3_thread_read` returned thread_not_found for ec20ee7c-91c2-4f61-a724-e579b1898d54 and two mcp:launch ids, on this host and hermes. TRX40 was unreachable on the tailnet. Context from those threads never arrived. |
| 15 | Stale checkout | The coordinating worktree (`t3/hillclimb-eval-integration`) was 9 commits behind origin/main at resume. |

## Dispositions (2026-11-29)

- Item 7: filed #7900.
- New in C2.1: `mine_sessions.py rank` misses `CLAUDE_CONFIG_DIR`, counts harness turns as corrections, splits prefixed names: filed #7902.
- #7767 adds scenarios under the deleted `tests/evals/skill-scenarios/`; heads-up comment posted on #7767 with the migration path.
- Item 13: not fixed; open for the coordinator thread.
- Items 2 and 3: not repo defects (see rows). Items 4, 8, 14: outside this repo (Claude Code CLI, T3 provider, T3 thread store); not filed here.
- Items 1, 5, 6: gates working as designed. Items 9 to 12: delegation and coordination, recorded only.
- C2 (grow, baseline, hillclimb 8 skills) not started; spend so far $3.339729 of $260.
