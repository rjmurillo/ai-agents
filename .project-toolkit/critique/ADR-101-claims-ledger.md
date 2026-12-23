# ADR-101 claims ledger, 2026-11-25

Claims in the 2026-11-25 amendment or edited sentences of ADR-101. The amendment names the `agent-*` environments as still existing; repository settings are not readable from the working tree, so that sentence rests on the owner and is not ledgered. Commands ran in the working tree of branch `ci/delete-agent-env-jobs` at head `7cfb378901` with the ADR amendments uncommitted. The deletion commit is `3f145f26fd` on base `e74b842786`.

| Claim | Kind | Command | Result |
|---|---|---|---|
| No file under .github reads ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, or COPILOT_GITHUB_TOKEN as a secret | absence | `grep -rEc 'secrets(\.\|\[.)(ANTHROPIC_API_KEY\|CLAUDE_CODE_OAUTH_TOKEN\|COPILOT_GITHUB_TOKEN)' .github \| grep -v ':0$' \| wc -l` | VERIFIED: 0 |
| ai-spec-validation.yml reads no secret | absence | `grep -cE 'secrets(\.\|\[)\|secrets:\s*inherit' .github/workflows/ai-spec-validation.yml` | VERIFIED: 0 |
| No workflow grants statuses: write | absence | `grep -rEc 'statuses:\s*write' .github/workflows \| grep -v ':0$' \| wc -l` | VERIFIED: 0 |
| codeql-analysis.yml still grants checks: write | path | `grep -nE '^\s+checks:\s*write' .github/workflows/codeql-analysis.yml` | VERIFIED: 199:      checks: write |
| Eleven workflows were deleted | count | `git show --name-status --format= 3f145f26fd -- .github/workflows \| grep -c '^D'` | VERIFIED: 11 |
| claude, slash-command-quality, software-engineering-library-activation, post-pr-retrospective are among the deleted | path | `git show --name-status --format= 3f145f26fd -- .github/workflows \| grep -E '^D.*/(claude\|slash-command-quality\|software-engineering-library-activation\|post-pr-retrospective)\.yml' \| wc -l` | VERIFIED: 4 |
| Two more workflows lost their agent-gated jobs (plugin-cli-smoke, pr-maintenance) | count | `git show --name-status --format= 3f145f26fd -- .github/workflows \| grep -E '^M.*/(plugin-cli-smoke\|pr-maintenance)\.yml' \| wc -l` | VERIFIED: 2 |
| No workflow declares an agent-* environment | absence | `grep -rEn 'environment:\s*agent-' .github/workflows \| wc -l` | VERIFIED: 0 |
| pull_request_target workflows are unchanged at three | count | `grep -lE 'pull_request_target' .github/workflows/*.yml \| wc -l` | VERIFIED: 3 |
| adr101-publisher.yml requests `checks: write` for an app token | path | `grep -n 'permission-checks' .github/workflows/adr101-publisher.yml` | VERIFIED: 151:          permission-checks: write |
| `BOT_PAT` is not referenced under .github | absence | `grep -rn 'BOT_PAT' .github \| wc -l` | VERIFIED: 0 |

## Second pass, 2026-11-25

Rows for the reworded clause at ADR-101 line 478, which now points to ADR-057. Commands ran on 2026-11-25 in the working tree of branch `ci/delete-agent-env-jobs` at head `879dff55b3` with the ADR amendments uncommitted. The deletion commit is `3f145f26fd` (2026-11-25).

| Claim | Kind | Command | Result |
|---|---|---|---|
| ADR-057 carries the amendment the pointer names | path | `grep -n '^## Amendment 2026-11-25' .project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md` | VERIFIED: 310:## Amendment 2026-11-25: the /spec CI leg is deleted |
| ADR-101 stays at 500 lines | count | `wc -l < .project-toolkit/architecture/ADR-101-enforcement-planes.md` | VERIFIED: 500 |

## Owner amendment, 2026-12-02

Source revision: `8429ed29af` (2026-12-02).

| Claim | Kind | Check | Result |
|---|---|---|---|
| Full Python suite runs on PRs targeting main and pushes to main | behavior | Read `.github/workflows/pytest.yml:28-35,318-323, matrix at 355-379, run step at 509-519, dedicated pins at 585-608` | VERIFIED: no path filter on either event; test job has no condition or dependency; eight partitions run the partition runner; the four excluded files in `run_pytest_partition.py:94-105` run through the dedicated pin steps |
| Partition runner has no change-aware selection | behavior | Read `scripts/ci/run_pytest_partition.py:146-224`; search workflows for `run_pytest_selected`, `pytest.*testmon`, `run_pytest_partition` | VERIFIED: partition runner uses fixed partition arguments; no alternate PR selector found in workflow search |
| Local pre-push no longer defines the retired pytest jobs | absence | Search `lefthook.yml` for `python-tests` and `zero-collection-tests` | VERIFIED: only comments about removal match |
| ADR remains 500 lines | count | `wc -l .project-toolkit/architecture/ADR-101-enforcement-planes.md` | VERIFIED: 500 |

## Factory verification amendment, 2026-12-22

Working tree based on `3592ef622d`. The dispatch rules are instructions for the
agent runner. The ledger below verifies what they require.

| Claim | Kind | Check | Result |
|---|---|---|---|
| Owner approved direction on 2026-12-20 | quote | Read the Notes on [issue #8329](https://github.com/rjmurillo/ai-agents/issues/8329) | VERIFIED. "Richard ruled the direction 2026-12-20." |
| Dispatcher pins launches and serializes integration | behavior | Read step 5 and Merge train in `dispatcher.md` | VERIFIED. Step 5 passes a full SHA and persists the request. The active slot includes integration and verification. |
| Factory tier and per-surface return rule | behavior | Read Factory verification and Merge train state in `dispatcher.md` | VERIFIED. The listed protected surfaces, mixed diffs and uncertain coverage are Tier A. Two verified same-day Tier B breakages promote the affected surface. |
| Dispatcher reports measured tokens per merge | behavior | Read Tokens per merged PR in `dispatcher.md` | VERIFIED. The token ratio uses covered verified merges. Receipts show incomplete coverage and name the policy SHA. Live savings are unmeasured. |
| The full required Python suite stays in force | behavior | Read `.github/workflows/pytest.yml` event triggers and the `test` job, then diff the workflow against `origin/main` | VERIFIED. All three `main` events are present, the `test` job has no job condition, and the workflow diff is empty. |
