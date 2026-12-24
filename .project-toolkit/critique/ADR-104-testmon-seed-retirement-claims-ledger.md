# ADR-104 Amendment 2026-12-24: Claims Ledger

Scope: `## Amendment 2026-12-24: Retire The Hosted Testmon Seed`, the Status
paragraph dated 2026-12-24, the historical seed bullet, the closed review
trigger and the changed Impact rows in
`.project-toolkit/architecture/ADR-104-gate-tier-placement-and-budgets.md`, and
`.project-toolkit/analysis/testmon-seed-review-2026-12-24.md`.
Tree: branch `fix/testmon-seed-review` at `280fdb9a84` (2026-12-24, base
`ae0544be06`), plus the uncommitted ADR. Run data comes from the GitHub Actions API, read 2026-12-24.

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| 1 | 3 of the 30 newest completed `main` push runs were red only because of the seed | count | `gh run list --workflow pytest.yml --branch main --event push --status completed --limit 30`, then `/actions/runs/<id>/jobs`, list jobs with conclusion `failure` | VERIFIED 2026-12-24: 51250344271, 51228624259, 51224054957. Two more runs (51400054123, 51397647252) failed the seed and `Run Python Tests` together |
| 2 | Seed runner time 1040 min over 30 runs, median 34.2 min | count | same job list, `completed_at` minus `started_at` of `Seed testmon database` | VERIFIED 2026-12-24: 1040 min, range 22 to 46 |
| 3 | Median run length 34.9 min with the seed, 17.4 min for the other jobs | count | same job list, last `completed_at` minus run `createdAt` | VERIFIED 2026-12-24 |
| 4 | 9 seed-only failures in 16 runs on 2026-11-28 | quote | issue #7833 body, Evidence section | VERIFIED against the issue text; the runs were not re-read |
| 5 | Three causes: 2 s assert, growth-ratio assert, `IndexError` on a file with no extension | behavior | issue #7833 body; job logs of the three runs in row 1; `git show eadfb8ecf5` (2026-12-23, PR #8352) | VERIFIED: 51250344271 logs `grew 328.9x for 4x the input`; 51228624259 and 51224054957 log `IndexError: list index out of range` in the third-party `testmon/testmon_core.py` `get_file` |
| 6 | The newest recorded hosted-seed download is 2026-11-28 | absence | `rg 'seeded .testmondata from testmon-db'` over Claude Code and Codex `*.jsonl` changed since 2026-11-27 on the owner's host | VERIFIED for that host and those transcripts: 14 dated hits, 2026-11-26 to 2026-11-28, and none later except this session's own search. Other hosts: NOT RUN |
| 7 | The 2026-12-15 attempt found no artifact and built a local database | quote | `.project-toolkit/metrics/gate-latency-w8/selection-regression-result.json`, keys `seed_attempt` and `seed_source`, branch `refactor/w8-gate-latency` (PR #8376, not on `main`) | VERIFIED: "no main push run has an unexpired testmon-db-[...] artifact"; `seed_source` is `local` |
| 8 | The full-suite opt-in was used on 2026-12-18 | behavior | transcript search for executed `git_hook_policy.py pytest` commands | VERIFIED: one command with `AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY=1`, 2026-12-18T17:00Z |
| 9 | No job in `pytest.yml` exceeds 10 minutes | count | `uv run pytest tests/workflows/test_pytest_job_timeout.py` | VERIFIED: passes with no exemption list; fails on `ae0544be06` (2026-12-24), where `testmon-seed` has `timeout-minutes: 60` |
| 10 | With no database the default run only collects | behavior | `_should_defer_cold_selection` body; `tests/validation/test_pre_push_cold_deferral.py` | VERIFIED |
| 11 | The build variable runs every partition under its own budget | behavior | `_suite_budget_seconds` body; `test_a_requested_build_runs_the_suite_from_nothing` | VERIFIED against stubbed children |
| 12 | Run 51476636820 went red on `Test duration trend` alone | behavior | `/actions/runs/51476636820/jobs` | VERIFIED: only that job has conclusion `failure` |
| 13 | Hosted artifacts expire after 7 days | quote | `git show ae0544be06:.github/workflows/pytest.yml`, `retention-days: 7` in the seed upload step | VERIFIED 2026-12-24 |
| 14 | Only the seed job set `AI_AGENTS_TESTMON_NO_SEED` and `AI_AGENTS_TESTMON_SEED_BUDGET_SECONDS` | absence | `git grep -nE 'TESTMON_(NO_SEED\|SEED_BUDGET)' ae0544be06 -- . ':!tests' ':!.project-toolkit'` | VERIFIED 2026-12-24: set only at `pytest.yml` lines 1031 and 1032; other hits are the reader and comments |
| 15 | The 2026-12-15 selection use was a measurement, and its unscoped run stopped at the budget | quote | the file in row 7, key `unscoped_full_command_run` | VERIFIED: exit 3, 187.7 s, "regression test never reached" |
| 16 | Cold, build and warm runs behave as Decision 3 says | behavior | `run_pytest` with real pytest and testmon 2.4.1 over one 22-test file, 2026-12-24 | VERIFIED: cold run collects and creates no database; build runs 22 tests; next run selects 0 of 22; both variables set exits 2. A whole-suite build: NOT RUN |
| 17 | A container clamps the build to 150 s | behavior | `_container_clamped` and `run_pytest` bodies | VERIFIED by reading; no container run |
| 18 | Run 51166131657 went red on `Python Security Checks`, not on the seed | behavior | `gh run view 51166131657 --json jobs`, failed jobs | VERIFIED 2026-12-24: failures are `Python Security Checks` and the `Main failure alert` it triggers |

## Refuting seat

One `analyst` seat (haiku), 2026-12-24, 90 s, 64040 subagent tokens. It returned
six corrections: two stale `test-result` and `test` line ranges, the unnamed
variables (row 14), the missing PR number in row 5, the tree named in Scope, and
undated table rows. All six are applied. It could not re-read run data
(`UNAVAILABLE`, no `gh`).
