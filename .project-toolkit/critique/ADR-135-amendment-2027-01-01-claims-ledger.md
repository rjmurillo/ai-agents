# ADR-135 Amendment 2027-01-01 claims ledger

Checked 2027-01-01 on branch `t3/lightweight-git-hooks-authoritative-ci`. "Base" is
`bdf0a8c548` (2027-01-01), and "branch" is `49dc7b8b95` (2027-01-01) plus the working tree.
The ledger covers the amendments of the same date in ADR-049, ADR-054, ADR-066, ADR-071,
ADR-073, ADR-086, ADR-104, ADR-134, and ADR-135.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| The owner gave the direction on 2027-01-01 | Quote | The owner's message in the session that made this change. No repository record holds it | VERIFIED by the writer. A reader cannot open it |
| Pre-push has 13 jobs, down from 22 | Count | Parsed `pre-push` in `lefthook.yml` at the base and on the branch | 22 and 13. VERIFIED |
| Nine jobs left pre-push | Count | Set difference of the two lists | `python-unreachable-statements`, `python-unused-arguments`, `import-boundaries`, `dash-prohibition`, `security-scan`, `pre-pr-validation`, `python-lint-advisory`, `hook-anchoring-e2e`, `plugin-load-e2e`. VERIFIED |
| `agents-write-targets` and `subprocess-encoding` left pre-commit | Path | Set difference of the two `pre-commit` lists | VERIFIED. The hook also gained `python-format-fix`, `secret-scan`, and `markdown-links`, so it has 49 jobs, up from 48 |
| `pre-pr-gates` runs 126 of 139 gates, four name another job, nine have none | Count | Grouped `_SEQUENCE` in `pre_pr_sequence.py` by `ci_owned_by` | 126, 4, 9. VERIFIED again on 2027-01-02, after two advisories that need a GitHub login lost their CI owner. The first count was 128, 4, 7 |
| CI runs 87 more gates and three more jobs | Count | 126 less the 39 of Decision 2, and the set difference of the jobs in `pytest.yml` | 87, counted again on 2027-01-02. `hook-replay`, `semgrep-changed-files`, `cli-e2e`. VERIFIED |
| `Run Python Tests` needs the three new jobs and `pre-pr-gates` | Behavior | Read `needs` of `test-result` in `pytest.yml` | VERIFIED |
| `hook-replay` runs the real hook and scans each commit | Behavior | Read the job, `replay_pre_commit.py`, and `secret_scan.py` | VERIFIED. A replay of a 44-file change passed on 2027-01-01, and a planted defect failed it |
| A secret that only a merge commit adds is found | Behavior | `test_secret_scan.py` with and without `--diff-merges=remerge` | 3 tests fail without the option. VERIFIED. The scan refuses a merge of more than two parents, because that option prints nothing for it |
| `cli-e2e` uses the marker filter of the hook, sends no model request, and gets no model credential | Behavior | Ran the job's tests on 2027-01-01 with an empty environment, an empty home, and the pinned CLIs | VERIFIED after one correction. An earlier run passed only because the workstation had a login; without one, four Claude tests failed. With the local API, 224 passed and 1 skipped (Grok, not installed). Removing the GitHub grant from the analyst fails the GitHub test. The setup step gets the job's read-only `GITHUB_TOKEN`. No run on a GitHub runner yet |
| An attribute cannot hide a secret from the scan of each commit | Behavior | `test_secret_scan.py`, a file marked `-diff` | VERIFIED. The scan of staged files still misses it, and CI finds it |
| Three memory checks read the whole memory index, each in less than 3 seconds | Count | Timed each job on 2027-01-01 | 2.40, 1.96, and 1.27 seconds. VERIFIED, one run each |
| Dependency audits report and do not block a merge | Behavior | Compared the audit jobs with the required contexts of `main` on 2027-01-01 | VERIFIED. Neither the `security` job nor Dependency Review is a required context |
| `workflow-local-run` skips a workflow that runs on each pull request into `main` | Behavior | `test_workflow_local_pull_request_filter.py` | VERIFIED after one correction. An earlier version ran `act` for any workflow with a `branches` filter |
| The hook-anchoring validator (ADR-066) and the lifecycle gate (ADR-073) run in `pre-pr-gates` | Path | Read both `_CI_Gate` entries in `pre_pr_sequence.py` | VERIFIED |
| The Semgrep scan stops at 480 seconds inside a 600 second job, and the on-demand scan at 840 | Count | `SEMGREP_RANGE_TIMEOUT_SECONDS`, `SEMGREP_TIMEOUT_SECONDS`, and `timeout-minutes` | 480, 10 minutes, 840. VERIFIED. `test_security_scan_budget_matches_adr.py` binds the rows of ADR-054 |
| One Semgrep run over 26 files took 112 seconds | Count | `git_hook_policy.py semgrep-range` on a workstation, 2027-01-01 | VERIFIED, one run |
| The flat worker limit is 210 seconds again | Count | `POOL_SECONDS` in `pre_pr_pool_deadline.py` | 210.0. VERIFIED |
| `pre_pr_headroom` is removed, and so is `already_run_by` | Absence | `git grep` over the repository for both names and for `AI_AGENTS_PRE_PR_FAST_STAGE_RAN` | No code uses them. Documents and metrics still name them. VERIFIED |
| `heavy_turn.py` has its own lock and keeps it | Path | `git grep -l heavy_turn` | `scripts/factory/heavy_turn.py`. Not part of this change |
| The Copilot hook cases run nowhere | Absence | The 2026-11-25 amendment of ADR-071, and `-m "not copilot"` in the job | VERIFIED |
| The pre-commit target of 60 seconds had no measurement | Quote | The sentence that this change replaces in ADR-104, at the base | VERIFIED |
| Pre-commit takes 5 seconds or less | Count | Three commits for each change class on a host at load 15 to 16 | NOT SHOWN. Python 5.1 s and Markdown 11.1 s. No run on an idle host exists, so the record calls 5 seconds a target |
| Test selection saturated shared hosts on 2026-11-26 | Quote | ADR-104, Amendment 2026-11-26 | VERIFIED |
| Five kinds of job stay local with no CI twin | Absence | Searched `.github`, `scripts/ci` and the gate registry for each job that stays at pre-push | VERIFIED after two corrections. Round 2 of the debate added the review marker check and the two advisory reporters |
| Three of the five exceptions to ADR-104 rule 3 end | Count | Compared its table with `lefthook.yml` | VERIFIED after one correction. An earlier text said four, but `python-type-check` stays |
| `count-ratchet-guard` runs the unused-argument check, and `test` runs the import-boundary check and ruff on the changed files | Path | Read `pytest.yml` | VERIFIED after one correction. The refuting seat showed that an earlier text named `test` for the unused-argument check |

## Refuting seat

One `analyst` seat on the `haiku` model read the ledger and the tree on 2027-01-01. It took
103 seconds and 79,912 tokens. It refuted one claim, corrected above. It also reported that
no job in `pytest.yml` runs `python-lint-advisory`. That name belongs to the hook only: the
step "Run ruff ratchet (changed Python files)" runs the linter, so the claim stays with its
text made more exact. It could not run git, so it did not check the lists at the base.
