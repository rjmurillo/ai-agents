# W8 final review, phase 2 (delta): PR 8376 at eaebb3abf6

- Reviewer model: Claude Opus 5.5 (`claude-opus-5-5`). This is not a Sol verdict.
- Authority: Richard, 2026-12-23, Opus review in place of `gpt-6.2-sol` for W8.
- Reviewed SHA: `eaebb3abf6667f94a0a520764dfaaee039b78b62` (2026-12-24), branch `refactor/w8-gate-latency`, local only.
- Delta from phase 1 (`a1d86a5b47`, 2026-12-24): own commits `6cb7c41c14`, `3ad671e060`, `0f0c5758a6`, `c2726cf9d0`, `f13fea5cdb`, `49f57a2de3`, `eaebb3abf6`, and merge `ff70294297` (parents `3ad671e060`, main `1ccf63a751`).
- Review worktree: detached at `<worktrees>/w8-opus-delta-eaebb3abf6`. I moved its HEAD to `a1d86a5b47` for the "before" runs and back to `eaebb3abf6`. I removed it with `git worktree remove` (exit 0) at the end. I did not fetch, and I did not touch the owner's worktree.
- Names in this file use the number ADR-133, which the pool record had until 2026-12-26. It is now ADR-134.

VERDICT: APPROVE

No findings. S1, S2 and S4 are fixed, each fix has a test that fails when the fix is removed, and I found no new defect.

Void-path defects: none found.

## 1. Are S1, S2 and S4 fixed?

Note: `w8-s1s2-repro.py` labels its two checks the other way round from the phase 1 findings. Its "S1" line runs `_check_transport` (phase 1 S2), and its "S2" line runs `base_ref_worker_state` (phase 1 S1). The results below use the phase 1 names.

All runs: `uv run --frozen python <script>` from the root of the review worktree, 2026-12-24.

| Finding | Command | At `a1d86a5b47` | At `eaebb3abf6` |
|---|---|---|---|
| S1 | `w8-s1s2-repro.py` | `S2 REPRODUCED: BaseRefreshTimeoutError` (the timeout escapes `base_ref_worker_state`) | `S2 state <function adopt_base_ref_state ...>`, note `initial base refresh failed ... Gates still run.` |
| S2 | `w8-s1s2-repro.py` | `S1 REPRODUCED: RuntimeError BaseRefreshTimeoutError does not cross the process boundary`, cause `TypeError(... missing 1 required positional argument: 'detail')` | `S1 ok` |
| S1, S2, real process | `w8-phase2-probe.py` (spawn `ProcessPoolExecutor`, initializer and args from `base_ref_worker_state`, warm-up times out twice) | `caller state raised: BaseRefreshTimeoutError` | `S1 worker lock: fetch_lock set: True`; `S2 transport: type ok, args ('origin/main', ' git fetch timed out\n')`; `S2 re-pickle equal str: True` |
| S4, real process | `w8-phase2-probe-s4.py` (caller `_retried` holds a timed-out fetch, warm-up answers; a gate in the spawned worker runs the same fetch) | `caller state arity: 4`; `S4 worker gate: PASS after asking the remote (asked=1)` | `caller state arity: 5`; `S4 worker gate: BLOCKED without asking (asked=0): could not refresh origin/main after 2 attempts ...` |

The probes are in `<sessions>/`. The S4 probe is the S1/S2 probe with one line changed by `sed`. At `a1d86a5b47` the S1 escape hides S4 when the warm-up itself times out, so the S4 probe puts the timed-out result in `_retried` directly.

## 2. Do the fixes bring a new defect?

I found none. What I checked:

- **The exception across the process boundary.** `BaseRefreshTimeoutError` now keeps the default `Exception.__init__`, so `args == (base_ref, detail)`, and `__str__` formats the message (`base_refresh.py:44-58`). Pickle rebuilds it as `cls(*args)`. A real spawn worker returned the same type, the same `args` and the same `str`. `_check_transport` passes it. The only raise site is `base_refresh.py:100`, with two arguments (`git grep -n "BaseRefreshTimeoutError(" -- scripts tests`). A construction with another number of arguments would make `str()` raise `ValueError`, but no code does that, so I do not count it.
- **Consumers of the exception.** `args` changed from one formatted message to `(base_ref, detail)`. The three catch sites read only `str(exc)`: `pre_pr.py:280-283` (the BLOCKED row detail), `check_adr_lifecycle.py:1929-1931` and `checks_ratchet.py:442-444`. `git grep -n -E "\.args\b|!r\}|repr\(" -- scripts/validation`, filtered on timeout and refresh, finds only `base_refresh.py:53`. `str()` of `BaseRefreshTimeoutError("origin/main", " Command timed out after 45s\n")` has the same md5 (`d6343c1b15...`) at `a1d86a5b47` and at `eaebb3abf6` (`w8-phase2-str.py`). So the serial BLOCKED row text does not change.
- **One class.** `pre_pr_jobs` imports `base_refresh` by bare name at run time (`pre_pr_jobs.py:80-81`), as `checks_common` does (`checks_common.py:42-46`). The `except` at `pre_pr_jobs.py:194` names `checks_common.BaseRefreshTimeoutError`, the same class. The worker test file and the retried test file import the same way.
- **No reset after adoption.** `reset_refresh_timeouts` has one production caller besides the worker, `checks_common._reset_gh_base_cache` (`checks_common.py:218`), and only `pre_pr.main` calls that (`pre_pr.py:438`). A worker does not run `pre_pr.main`, so nothing clears the adopted results in a worker.
- **Cache key.** The key is the full fetch command, which holds `-C <repo_root>` (`checks_common._refresh_remote_base`). The worker gets the same `repo_root` in its state, so caller and worker keys match. The adopted state is a tuple of strings and ints: it pickles (`test_the_state_carries_the_results_of_the_caller`, and the real spawn above).
- **The fetch lock across a retry.** `_refresh_remote_base` holds the lock across `run_with_timeout_retry`, so one holder can keep it for 15 s + 45 s plus stop grace. `WAIT_SECONDS` is 30 s, so a waiter then fetches without the lock. This was true at `a1d86a5b47` too. The delta changes only the record: the FAIL-OPEN row (`f13fea5cdb`) now names this case, and its numbers match the code (`REFRESH_TIMEOUTS_SECONDS = (15, 45)`, `POOL_SECONDS = 210.0`). The S4 fix makes this case rarer: when the caller's warm-up timed out, workers no longer fetch that command.
- **Pool start with a slow or dead remote.** The warm-up costs the same time as before the fix: the timeout was raised after both attempts at `a1d86a5b47` as well. That time counts against the pool deadline (`pre_pr_pool.py:242-245`), unchanged. A refused remote raises `BaseRefUnavailable`, which is not a timeout and is not cached, so each gate fetches again in both serial and pooled runs, as before.
- **Serial against pool.** With the fix, a timeout the caller met before the pool opened gives BLOCKED in every worker without a fetch, as in the serial run. A retry whose second attempt answered is also adopted, so a worker reuses that good result, as a serial gate does. The one difference that stays (a timeout first met after the pool started stays in the process that met it) is stated in `retried_snapshot` and in the `pre_pr_jobs` module docstring.

## 3. Do the tests fail when the fix is removed?

Yes. I applied each mutation in the review worktree, ran `uv run --frozen python -m pytest -q -p no:cacheprovider -o addopts= -x` on `test_pre_pr_jobs_base_ref.py`, `test_pre_pr_jobs_retried.py`, `test_pre_pr_pool_worker_entry.py` and `test_base_refresh_timeout.py`, then restored the file with `git checkout --`. `git status --porcelain --untracked-files=no` was empty at the end.

| Mutation | Fix | Failing test |
|---|---|---|
| M1: `except checks_ci_parity.BaseRefUnavailable:` only | S1 | `test_pre_pr_jobs_base_ref.py::TestTheCallerFetchesBeforeTheWorkers::test_a_refresh_timeout_preserves_worker_state_and_the_fetch_lock` |
| M2: restore the old one-message `__init__(base_ref, detail)` | S2 | `test_pre_pr_pool_worker_entry.py::TestWorkerEntry::test_it_sends_every_error_the_runner_maps_to_a_state[timeout]` |
| M3: hand `()` in place of `retried_snapshot()` | S4 | `test_pre_pr_jobs_retried.py::...::test_the_state_carries_the_results_of_the_caller` |
| M4: drop `reset_refresh_timeouts(retried)` from the worker | S4 | `test_pre_pr_jobs_retried.py::...::test_a_worker_that_adopted_them_raises_without_asking_the_remote` |
| M5: adopt without `_retried.clear()` | S4 | `test_pre_pr_jobs_retried.py::...::test_a_worker_holds_the_results_of_the_caller_and_no_other` |

Unmutated runs at `eaebb3abf6`:

- 8 files (`test_pre_pr_jobs_base_ref.py`, `test_pre_pr_jobs_retried.py`, `test_pre_pr_pool_worker_entry.py`, `test_base_refresh_timeout.py`, `test_pre_pr_jobs.py`, `test_pre_pr_jobs_equivalence.py`, `tests/test_gh_base_ref.py`, `test_pre_pr_console.py`): 98 passed in 6.74 s.
- 9 files (`test_pre_pr_jobs_equivalence.py`, `test_pre_pr_pool_kill.py`, `test_pre_pr_pool_lost.py`, `test_pre_pr_pool_refusal.py`, `test_pre_pr_pool_directory.py`, `test_pre_pr_pool_broken_stop.py`, `test_validator_count_cap.py`, `test_pre_pr_jobs_writers.py`, `test_base_fetch_lock.py`): 83 passed in 39.83 s. The 1-minute load at the start was 14.08 on 48 CPUs.
- `ruff check` and `ruff format --check` on the 5 changed Python files: clean. `mypy` on `base_refresh.py` and `pre_pr_jobs.py`: no issues. Added lines in the delta hold no U+2014 or U+2013.

## 4. Do the docstrings and the five records say what the code does?

Yes, for each statement I checked:

- `BaseRefreshTimeoutError` docstring (args survive the pickle), `reset_refresh_timeouts`, `retried_snapshot` (the one remaining difference, worker or caller), and the `pre_pr_jobs` module docstring ("a timeout that the caller met before the pool opened"): each matches the code and the probes above.
- `base_ref_worker_state` note "Gates still run.": true. Gates run; a gate whose command the caller cached raises at once.
- `FAIL-OPEN-INVENTORY.md` row `base_fetch_lock.py`: the retry runs inside the lock at `_refresh_remote_base`; 15 s, 45 s, 30 s and 210 s match the constants.
- `SHIFT-LEFT.md` and `gate-latency-w8-shared-writes.md`, the `.gone` removal: `pool_directory` removes `<dir>.gone` at the end when `lstat().st_uid` equals the owner, and `_exit_now` does the same before `os._exit` (`pre_pr_pool_stop.py:110-123`, `209-232`).
- `gate-latency-w8-results.md`, load table: I recomputed the warm `workflows` rows from `load-record.json`. Kept runs only: median start load 6.79 (A) and 6.22 (B). With the two stopped pairs: 9.23 for both, min 2.19 and 2.99, max 15.88 and 13.48, end max 13.48 and 19.73, running tasks 1/5/11 and 2/6/19, waits 60 and 0. All match the text and the table.
- `gate-latency-w8-results.md`, pair 1: `worker-pool-set10.json` holds `{'summary_error': 'FileNotFoundError'}` for warm `workflows` pair 1, and pair 5 (hook exit 1) holds 8 workers, 132 offered, empty `gates_run_in_caller`. This matches "that run included" and "wrote no summary".
- S3: ADR-133 has no change in the delta (`git diff --stat a1d86a5b47 HEAD -- .project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md` printed nothing). The delta does not make S3 worse.
- Set 10 is now void, as expected. The void command from `gate-latency-w8-results.md` prints `f13fea5cdb`, `c2726cf9d0`, `0f0c5758a6`, `3ad671e060` at `eaebb3abf6`. The results file says set 10 stands only while that command prints nothing, so the record is consistent. Set 11 has to measure a commit at or after `f13fea5cdb`. `49f57a2de3` and `eaebb3abf6` change tests only.

## 5. The merge and the whole branch

- **Merge `ff70294297`.** `git merge-tree --write-tree 3ad671e060 1ccf63a751` exits 0 with tree `58e36c9c61`, the same tree that `ff70294297` records. `git show --cc ff70294297` prints no hunk. So nothing was resolved by hand. Two files changed on both sides: `checks_ci_parity.py` (main changed one docstring of `validate_unused_dependencies`) and `FAIL-OPEN-INVENTORY.md`.
- **What main brought under the void paths** (`ebaf4a80d7..1ccf63a751`): 24 files, among them the removal of the `testmon_seed*` modules and their `pyproject.toml` mypy entries. No branch file references `testmon_seed` (`git grep -n testmon_seed HEAD -- scripts tests lefthook.yml .github` printed nothing). Main changed neither `lefthook.yml` nor the gate table. By the method, a merge of main does not void the numbers.
- **New shared writes from main.** The gates now run in workers, and main changed 24 files under `scripts/validation/` after the last serial-against-pool comparison (`c2cf32ab34`). I grepped the added lines of `git diff ebaf4a80d7 1ccf63a751 -- scripts/validation` for `fetch`, `_refresh_remote_base`, `write_text`, `write_bytes`, `open(` with `w` or `a`, `unlink`, `rmtree`, `os.replace`, `rename`, `mkdir`, `--fix`, `checkout`, `reset --`, `stash` and `tempfile`. One hit writes: `dispatch_closure_report.py:130` appends to `$GITHUB_OUTPUT`. Only `.github/workflows/enforcement-closure.yml` runs that family of scripts; `git grep` finds none of the new modules in `lefthook.yml`, `pre_pr_sequence.py` or `checks_*.py`. Main did not change `pre_pr_sequence.py` or `pre_pr.py`. I found no new shared write that `gate-latency-w8-shared-writes.md` would need to cover.
- **Branch file set.** `git diff --name-only 1ccf63a751 HEAD` against `git diff --name-only ebaf4a80d7 a1d86a5b47` differs by two files only: `scripts/validation/base_refresh.py` and `tests/validation/test_pre_pr_jobs_retried.py`, both in the delta. This shows that the branch adds no file outside the delta since phase 1. It does not show that phase 1 missed nothing: phase 1 reviewed part of the branch, and its unread items are listed under "Not checked" below. Size at `eaebb3abf6` against `1ccf63a751`: 136 files, 18,077 insertions, 132 deletions (2026-12-24).
- **Merge with current main.** `git merge-tree --write-tree HEAD origin/main` with the local `origin/main` at `7fd225b492` (2026-12-24) exits 0. I did not fetch; another session moved that ref. Main changed `scripts/validation/` files after `1ccf63a751`, for example `check_capability_graph.py`. A later merge of main does not void set 11 under the method.

In what I checked of the whole branch, I found nothing that must stop a merge. The checks are the ones in this section and in phase 1.

## Not checked

- I did not run the full pytest suite, `pre_pr.py`, or the pre-push hook at `eaebb3abf6`.
- I did not run a full `pre_pr.py --jobs` with a real slow remote. The probes replace the fetch with a function that returns a timed-out result.
- The CI state and the review threads of PR 8376 (the branch is local only).
- The reflog claim "19 fetches and one fast-forward" and the cause of the two stops in `gate-latency-w8-results.md`: they rest on untracked driver records and the shared clone's reflog, which I did not read.
- The `SHIFT-LEFT.md` statement "A part of the tree can still stay": I read the code path, but did not run it.
- The main commits after `1ccf63a751`, and macOS and Windows behavior.
- A serial-against-pool comparison at the merged head. The last one is at `c2cf32ab34`, before the merge of `1ccf63a751`. The grep above is the only check of main's changes under the pool.
- Inherited from phase 1, still not checked, on void paths:
  - whether `REWRITES_THE_TREE` lists every gate that writes the tree, and each row of `gate-latency-w8-shared-writes.md` (I ran `test_pre_pr_jobs_writers.py`, 83-test batch above, but did not read it);
  - a `SIGALRM` from `PoolDeadline.startup` that arrives inside `ProcessPoolExecutor.submit` between a lock acquire and its `try`;
  - the test code of the other new files under `tests/validation/` that phase 1 did not read.
- Inherited from phase 1, still not checked, off void paths: ADR-133 debate logs 1 to 8, the claims ledger, the raw hook logs of set 10.

## Workspace

I removed the review worktree with `git worktree remove` after the review. The probe scripts stay in `<sessions>/`: `w8-phase2-probe.py`, `w8-phase2-probe-s4.py`, `w8-phase2-str.py`.
