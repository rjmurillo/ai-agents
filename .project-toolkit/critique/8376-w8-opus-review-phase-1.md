# W8 final review, phase 1: PR 8376 at a1d86a5b47

- Reviewer model: Claude Opus 5.5 (`claude-opus-5-5`).
- Authority: Richard, 2026-12-23, Opus review in place of `gpt-6.2-sol` for W8 only.
- Reviewed SHA: `a1d86a5b47` (2026-12-24), branch `refactor/w8-gate-latency`.
- Base: `ebaf4a80d74752ee581c4b9fb6438c6d0facca4d` = `git merge-base origin/main a1d86a5b47` (2026-12-24).
- Diff size on 2026-12-24 at `a1d86a5b47`: 134 files, 17,787 insertions, 127 deletions.
- Review worktree: a detached worktree at `a1d86a5b47` under `~/src/worktrees/ai-agents/`, removed with `git worktree remove` at the end of the review. I did not touch the worker thread's worktree.
- Names in this file use the number ADR-133, which the pool record had until 2026-12-26. It is now ADR-134.
- One edit after the review, 2026-12-26: a bullet on the diff between two commits named the uv lock file by its path, which the push-lock check read as a lock path. The bullet now names it in words.

VERDICT: CHANGES

One should (S1) and three nits. No blocker.

## Findings

S1 [should] scripts/validation/pre_pr_jobs.py:195 `base_ref_worker_state` does not catch `BaseRefreshTimeoutError`. A slow remote when the pool starts drops the whole worker state, the fetch lock included.
- Why: the `except` clauses at lines 195 and 198 catch `BaseRefUnavailable` and `(OSError, RuntimeError, ValueError)`. `BaseRefreshTimeoutError` subclasses `Exception` directly (`scripts/validation/base_refresh.py:41`), so it escapes. Then `pre_pr_pool._computed` (`scripts/validation/pre_pr_pool.py:217-226`) returns `(None, ())`, and `start_worker` adopts nothing. As a result each worker:
  - sets no `checks_common.fetch_lock`;
  - runs its own `gh pr view` query;
  - prints the `[base-ref] selected` note again.
  The comment at lines 199-200 says this outcome must not happen: "The workers still need the rest of the state: with none, a worker sets no fetch lock". `gate-latency-w8-shared-writes.md:73` says that each gate process held the lock before its `git fetch`.
- Impact. The trigger is a caller warm-up whose fetch times out twice: 15 s, then 45 s (`base_refresh.REFRESH_TIMEOUTS_SECONDS`, `base_refresh.py:32`).
  - The retry cache `_retried` (`base_refresh.py:90-107`) lives in each process, and a spawned worker starts with it empty. So each worker fetches again, now with no lock.
  - Suppose the remote answers again and `origin/<base>` moved. Then the seven fetch gates in up to 8 workers fetch at the same time. The docstring of `base_fetch_lock.py:8-10` records that case: 140 of 160 concurrent fetches lost with `cannot lock ref`.
  - A lost fetch raises `BaseRefUnavailable`, so the gate records a FAIL row and the push stops with exit 1. With the state adopted, the same run fetches in turn and passes.
  - The cost is limited by `base_fetch_lock` itself, which calls the lock "an aid, never a condition". But here the lock is gone for the whole run, not only after the 30 s wait.
  - Also, up to 8 extra `gh pr view` calls and repeated notes break the "one query and one note per run" claim in the module docstring (`pre_pr_jobs.py:25-32`).
- Repro: I ran this on 2026-12-24 in a checkout of `a1d86a5b47`, as `uv run --frozen python probe.py` from the repo root.
  ```python
  import sys
  from pathlib import Path

  sys.path[:0] = ["scripts/validation", "."]
  import checks_common, checks_ci_parity, pre_pr_jobs
  from base_refresh import BaseRefreshTimeoutError
  from scripts.validation import pre_pr_pool


  def slow(*_a, **_k):
      raise BaseRefreshTimeoutError("origin/main", "git fetch timed out")


  checks_common.resolve_branch_base_ref = lambda _root: "origin/main"
  checks_ci_parity.require_base_ref = slow
  root = Path(".").resolve()
  state = pre_pr_pool._computed(lambda: pre_pr_jobs.base_ref_worker_state(root))
  print("worker state:", state, "| fetch lock in workers:", state[0] is not None)
  ```
  Output: `NOTE: --jobs: the state for the workers was not computed (BaseRefreshTimeoutError: ...); each worker computes its own, and its fetches take no fetch lock.` then `worker state: (None, ()) | fetch lock in workers: False`.
- Fix: add `BaseRefreshTimeoutError` to the first `except` at line 195, beside `BaseRefUnavailable`. The function then still returns `adopt_base_ref_state` with the lock. Add a test beside `tests/validation/test_pre_pr_jobs_base_ref.py`: make the warm-up raise `BaseRefreshTimeoutError` and check that the returned initializer is `adopt_base_ref_state`.
- Void path: yes (`scripts/validation/pre_pr_jobs.py`).

S2 [nit] scripts/validation/base_refresh.py:44 `BaseRefreshTimeoutError` cannot cross the worker boundary. A gate's own BLOCKED timeout in a worker is reported as a lost worker result, and the gate runs a second time in the caller.
- Why: `BaseRefreshTimeoutError.__init__(self, base_ref, detail)` hands one formatted message to `Exception`, so `args` has one item. `pre_pr_pool_worker._check_transport` (`scripts/validation/pre_pr_pool_worker.py:124-144`, called at line 187) rebuilds the exception from `__reduce_ex__` as `cls(message)`. That call raises `TypeError`, so `run_gate` raises `RuntimeError("BaseRefreshTimeoutError does not cross the process boundary")`. `PooledGate.__call__` (`scripts/validation/pre_pr_pooled_gate.py:186-222`) takes that for a transport failure, prints "no result from its worker", and runs the gate inline. This breaks that function's own contract: "A gate's own raise arrives as data in `run.error`".
- Impact: the final state stays BLOCKED with `reason=timeout`, the same as the serial run. The rerun costs little when the caller's warm-up already timed out, because the caller's `_retried` cache then raises at once. A remote that turns slow only after the warm-up costs one more retry of up to 60 s in the caller. The pool deadline does not bound that retry, but `base_refresh` does. The real costs are these:
  - the stderr note names a false cause;
  - the summary JSON lists each such gate in `gates_run_in_caller`;
  - `workers` can read 0 when every offered gate ran in the caller (`pre_pr_jobs.py:131`).
  A timing record that reads `worker_pool` would then show a pool failure that did not happen.
- Repro: I ran this on 2026-12-24 in a checkout of `a1d86a5b47`.
  ```python
  import sys
  from concurrent.futures import Future

  sys.path[:0] = ["scripts/validation", "."]
  from scripts.validation.pre_pr_pooled_gate import PooledGate
  from scripts.validation.pre_pr_pool_worker import _check_transport
  from base_refresh import BaseRefreshTimeoutError

  try:
      _check_transport(BaseRefreshTimeoutError("origin/main", "timed out"))
  except RuntimeError as refused:
      transport = refused  # __cause__: TypeError ... missing 1 required positional argument: 'detail'
  calls = []


  def inline():
      calls.append(1)
      raise BaseRefreshTimeoutError("origin/main", "timed out")


  future = Future()
  future.set_exception(transport)
  gate = PooledGate(future, inline, "Python Duplicate Code Detection")
  try:
      gate()
  except BaseRefreshTimeoutError:
      pass
  print("inline runs:", len(calls), "| ran_in_caller:", gate.ran_in_caller)
  ```
  Output: `NOTE: Python Duplicate Code Detection: no result from its worker (RuntimeError: BaseRefreshTimeoutError does not cross the process boundary); running the gate in this process.` then `inline runs: 1 | ran_in_caller: True`. `MissingScriptSkip` and `BaseRefUnavailable` pass `_check_transport`.
- Fix: make the exception rebuild from its pickle. Keep `base_ref` and `detail` as attributes and add `__reduce__` that returns `(type(self), (self.base_ref, self.detail))`. Add a test that runs `_check_transport` on each exception that `run_validation` maps to a state: `MissingScriptSkip`, `BaseRefreshTimeoutError`, `BaseRefUnavailable`.
- Void path: yes (`scripts/validation/base_refresh.py`).

S3 [nit] .project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md:393 ADR-133 still describes set 9 as the live record. Two of its claims about committed files are false at `a1d86a5b47`.
- Why:
  - Line 393 says "The stage record now holds set 9 (2026-12-24)". At `a1d86a5b47`, `gate-latency-w8-stages.md:11-12` holds set 10 (arm A `ebaf4a80d7`, arm B `ce39d5d9ea`).
  - Lines 361-362 say that the set 9 times "are in `gate-latency-w8-results.md`". That file now holds set 10 and calls set 9 void (`gate-latency-w8-results.md:19-39`).
  - Line 372 states the void rule. Six commits of 2026-12-24 under `scripts/validation/` met it (`gate-latency-w8-results.md:29-32`), but no amendment records that set 9 is void or adds set 10.
- Repro: `git show a1d86a5b47:.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md | grep -n "set 10"` prints nothing. `git show a1d86a5b47:.project-toolkit/metrics/gate-latency-w8-stages.md | sed -n 11,12p` names `ce39d5d9ea`.
- Fix: add an amendment that marks set 9 void, names the six commits, gives the set that stands at the merged head, and corrects lines 361-362 and 393. AGENTS.md requires the adr-review log for ADR edits outside the frontmatter. A fix to S1 or S2 voids set 10 too, so write this amendment after the new set.
- Void path: no.

S4 [nit] scripts/validation/pre_pr_jobs.py:206 The caller does not hand its refresh-timeout cache to the workers, so a slow remote can give a verdict that differs from the serial run's.
- Why: `base_ref_state` copies `_gh_pr_base_cache` and the logged failures, but not `base_refresh._retried`. In the serial run, the first timed-out refresh is cached, and every later fetch gate is BLOCKED at once. With workers, each worker tries again. A remote that answers again later gives PASS rows where the serial run gives BLOCKED rows.
- Impact: the pooled verdict comes from a fresh fetch, so it is at least as sound as the serial verdict, but the two runs differ. The intent asks for the same verdicts. I found no test or record that names this difference. `pre_pr_jobs.py:30-32` names the only difference it accepts: a note that prints more than once.
- Repro: read only, from the code paths above. I did not run it.
- Fix: either document it beside the difference at `pre_pr_jobs.py:30-32`, or add `_retried` to the adopted state.
- Void path: yes for a code fix (`scripts/validation/`). No for the docstring.

## What I checked and found sound

- Order and verdicts:
  - `started_gates` starts only the rows that `pre_pr_sequence.skip_reason` lets run, and the loop reads that same function. A name that two rows share never starts.
  - `reading_started` pops each result by name at the row's place, and `run_validation` records it.
  - A started gate ends in one of three ways: its worker's result, a run in the caller, or a failed row with `reason=timeout`.
  - I found no path that records PASS for a gate that did not run.
- Timeouts outside a gate: `recording_pool_timeout` records a blocking `Gate Worker Pool` row. After the deadline, `close` removes the directory and stops the workers without a wait.
- Stop paths:
  - `stop_on_sigterm` raises a `BaseException`, which a gate's `except Exception` cannot catch.
  - `subprocess_runner._sigterm_raises` leaves a handler that is already set in place (`subprocess_runner.py:300-306`).
  - The watch thread ends the worker when the caller dies or the pool directory goes, then exits hard after `STOP_GRACE_SECONDS`.
- Signal targets: `signal_child` refuses pids of 1 or less. The caller signals a recorded pid only while its `/proc` start time still matches, and uses `killpg` only for a pid that leads its own group.
- The `.gone` tree removal checks the owner with `lstat`.
- Fetch lock:
  - `flock` with a 30 s wait and `O_NOFOLLOW`, one lock file per clone, keyed on the common git directory.
  - `git grep` at `a1d86a5b47` finds no package-path import of `checks_common` under `scripts/`. So each caller of `_refresh_remote_base` reads the one module global where the lock is set: `check_adr_lifecycle`, `checks_ci_parity`, `checks_common`, `checks_ratchet` and `nl_debt_ceiling`.
- Renamed function: `git grep -n "_require_base_ref" a1d86a5b47` finds the old name only in `prepare_pr_body.py` and `pr_evidence_rules.py` of the github skill. That is a different function. Nothing calls `checks_ci_parity._require_base_ref`.
- Prior notes: `git grep` for `BaseRefreshTimeoutError` and "cross the process boundary" under `tests/validation` and `.project-toolkit` at `a1d86a5b47` finds no test or record that accepts S1 or S2.
- No file under `scripts/`, `tests/`, `lefthook.yml`, `pyproject.toml` or the uv lock file changed between `ce39d5d9ea` and `a1d86a5b47` (`git diff --stat` printed nothing). So set 10 measured the code under review.
- Results file against the run files. I recomputed nearest-rank percentiles from `wall_clock_seconds`:
  - Warm Python arm A: p50 188.4 s, p95 198.7 s, min 183.0 s, max 212.9 s.
  - Warm Python arm B: p50 70.7 s, p95 76.9 s, min 68.9 s, max 77.1 s.
  - Both match `gate-latency-w8-results.md:57-58`. The cold, Markdown and workflows medians and ranges match their JSON summaries.
  - All 20 kept runs of each warm Python arm exited 0 with `tree_mutated` false. `pre-pr-validation` passed in all 20 runs of each arm. The longest arm B run of that job took 39.77 s.
- Fixture pairs: the parent of each fixture commit is its arm commit (`d76feb8ccc` on `ce39d5d9ea`, `ded65aa1ba` on `ebaf4a80d7`, and the same for Markdown and workflows). The two Python fixture diffs have the same md5.
- `worker-pool-set10.json`: every arm B run that exited 0 had 8 workers, 132 gates offered, and an empty `gates_run_in_caller`.
- One process against 8 workers at `c2cf32ab34`: the same 138 rows in the same order, with the same state, reason and finding count in each row. Only the examined count of `validate_tmp_worktrees` differs (7864 against 7883). That gate counts machine state and is advisory.
- The selection receipt `validation-ce39d5d9ea.json` matches `gate-latency-w8-proofs.md:33-49`:
  - control: 6,005 tests selected, 0 failed;
  - S1 to S6 all caught, with 3 of the 5 listed selectors of S6 selected;
  - longest run 83.4 s.
- Validator cap: `PRE_PR_GATE_CAP = 138` equals the 138 rows. `LEFTHOOK_JOB_CAP = 77`.
- Targeted tests. I ran 8 test files in the review worktree on 2026-12-24 with `uv run --frozen python -m pytest -q -p no:cacheprovider -o addopts=""`:
  - `test_pre_pr_jobs_equivalence.py`, `test_pre_pr_pool_kill.py`, `test_pre_pr_pool_lost.py`, `test_pre_pr_pool_refusal.py`;
  - `test_pre_pr_pool_directory.py`, `test_pre_pr_pool_broken_stop.py`, `test_validator_count_cap.py`, `test_pre_pr_jobs.py`.
  Result: 72 passed in 40.63 s. The 1-minute load at the start was 55.8 on 48 CPUs.

## Not checked

- Test code. I read only `test_validator_count_cap.py`, and only its constants and test names. I ran the 8 files above. I did not run or read the other new test files under `tests/validation/`, and I did not run the full pytest suite or `pre_pr.py`.
- The CI state and the review threads of PR 8376.
- Raw hook logs of set 10. I read only the committed JSON and Markdown records. The two arm B workflows runs that exited 1 (pairs 1 and 5) are blamed on a shallow clone that another session wrote (`gate-latency-w8-set-2.md:418-509`). That cause rests on timestamps in prose, and I did not check it.
- Each row of `gate-latency-w8-shared-writes.md`, and whether `REWRITES_THE_TREE` lists every gate that writes the tree. I did not read `test_pre_pr_jobs_writers.py`.
- macOS and Windows behavior. I only read the guards that keep those platforms serial.
- A `SIGALRM` from `PoolDeadline.startup` that arrives inside `ProcessPoolExecutor.submit` between a lock acquire and its `try`.
- ADR-133 debate logs 1 to 8, the claims ledger, `SHIFT-LEFT.md` and `FAIL-OPEN-INVENTORY.md`.
- The run time of the S1 and S2 paths. The times in their impact notes come from the retry limits in the code, not from a run.
