# Pre-push wall clock is python-tests; everything else is noise

> **SUPERSEDED on its headline claim, 2026-09-16.** The title is no longer
> true. `python-tests` is not the pre-push wall clock and has not been since
> some point between 2026-08-19 and 2026-09-16. Re-measured at commit
> `1251644dd` on a 4-CPU container with
> `scripts/metrics/gate_latency.py`, markdown change class, two repetitions:
>
> ```text
> whole hook           126.16s   (worst observed of 2)
>   pre-pr-validation   93.80s
>   count-ratchets      23.68s
>   zero-collection-tests 18.31s
>   python-tests        15.20s
> ```
>
> `python-tests` fell from 498.52s to 15.20s and from 73 percent of the hook
> to 12 percent; the total fell from about 679s to 126s. **`pre-pr-validation`
> is the wall clock now**, at 74 percent of it. This memory's own 2026-09-11
> note said the 679s figure was stale and gave no replacement; that
> replacement is the line above.
>
> The reason for the drop is not established here. The push measured in 2026-08
> was one markdown file with the suite running in full; the 2026-09 capture
> supplies a markdown change class the same way, so the change is somewhere in
> how `python-tests` selects work, not in the change class. Do not infer the
> cause from this note.
>
> Everything below is the 2026-08-19 record, kept because it is evidence and
> because its method sections (contention ratios, the partition breakdown, the
> measured non-levers) were never disproved. Read its figures as that date's,
> not as current. Full record and method:
> `.project-toolkit/metrics/gate-latency-v0.7.0.md`, PR #5813, epic #5456 gate 3,
> issue #5318 items 1 and 2.

Measured on a real push of one documentation file, 2026-08-19, 4-CPU container,
branch `claude/pre-push-hook-duration-vru1ti`. Lefthook 2.1.10 per-job times as
the hook reported them:

```text
repair-packed-refs        0.16s
mutation-safety           0.15s
push-ref-staleness        0.84s
stdin piped group         1.80s
fast parallel stage      56.21s   (max member merge-tree-ratchet 22.17s)
security-scan             0.41s   (nothing scannable in the push)
expensive parallel group 620.03s
  python-tests           498.52s
  pre-pr-validation      110.12s
  the other ten jobs     under 3s each
```

Total about 679s, 11.3 minutes, to push one markdown file. The suite ran in
full: nothing in the pre-push graph scopes `python-tests` to the push range,
while CI's `pytest.yml` does apply a paths filter and skips the suite for
unrelated markdown.

The `pre-pr-validation 110.12s` and `Total about 679s` figures above are now
stale for the lefthook pre-push path specifically, since PR #5418 (see the
2026-09-11 correction below) removed five duplicated gates from that job;
this has not been re-measured, so no replacement number is given here.

## Where the time actually is

`python-tests` runs four partitions in a `for` loop
(`git_hook_policy.py` `run_pytest`), so they add rather than overlap. Isolated
on the same box:

```text
bulk       28327 tests  257.90s   54%
mutation      24 tests  166.64s   35%
safe-push     46 tests   36.89s    8%
pr-autofix    30 tests    8.84s    2%
                        -------
                         475s
```

The mutation partition is 35 percent of the job for 24 tests because each test
runs `git worktree add` on the whole repo plus a nested pytest, serialized by
the global lock in `scripts/testing/mutation_workspace_git.py`
(`_serialized_worktree_state`), so `-n 4` does not help it. CI runs mutation,
safe-push, and pr-autofix as separate parallel matrix legs at
`timeout-minutes: 10`, so dropping them locally loses no gate.

## Contention factors, measured rather than assumed

In-hook divided by isolated, same box, same day:

```text
python-tests        498.52 / 475.00  = 1.05
pre-pr-validation   110.12 / 103.25  = 1.07
fast parallel stage  56.21 /  21.05  = 2.67
```

The expensive jobs barely stretch. The fast stage nearly triples, because
fifteen short jobs contend for four cores at once. Do not carry a standalone
number for a fast-stage job into a timeout decision (`ci-scripts.md` MUST-16).

## The same work runs twice in one hook

The fast stage runs all eight count ratchets as parallel lefthook jobs. Then
`pre-pr-validation` runs the identical eight again, serially through
`uv run`, as its `Count Ratchets` gate (`checks_ratchet.py` `RATCHETS`):
38.37s of its 103.25s. `Unreachable Code Detection` (5.83s),
`Path Normalization` (1.72s), and `Planning Artifacts` duplicate fast-stage
jobs the same way. The hook is `piped: true`, so `pre-pr-validation` cannot
start unless the fast-stage copies already passed; the second run cannot
discover anything.

**Correction, 2026-09-11**: fixed. PR #5418 (`perf(hooks): consolidate
pre-push ratchets`, merge commit `4e33c4baa0b070ef35ffe4b491fcd9ff16d49223`)
added `AI_AGENTS_PRE_PR_FAST_STAGE_RAN` (`lefthook.yml:590`) and the skip
check at `scripts/validation/pre_pr_sequence.py:543-554`, so
`pre-pr-validation` now skips `Count Ratchets`, `Unreachable Code
Detection`, `Path Normalization`, `Planning Artifacts`, and `Em/en-dash
Prohibition` when the pre-push hook set the env flag, pinned by
`tests/validation/test_pre_pr_sequence_registry.py:133-266`
(`FAST_STAGE_DUPLICATES`, five gate names). The duplicate no longer runs
under `lefthook` pre-push. `uv run python
scripts/validation/pre_pr.py`, run by hand, still executes every gate
(the env flag is unset outside the hook), so the measurements above stay
accurate for that invocation path. Recorded in
`.project-toolkit/metrics/control-plane-dispositions-v0.7.0.md` as a `KEEP` row.

## Measured non-levers, so nobody re-derives them

```text
mypy                     1.07s cold, 0.16s warm (scoped to files differing from origin/main)
advisory jobs            at most 1.04s each on a checkout with no worktrees
semgrep                  6.68s for 7 files, 310 rules
pre_pr.py --quick        saves 1.89s of 103.25s, the four quick gates are cheap now
```

`--skip-tests`, `SKIP_TESTS`, and `--verbose` were parsed by `pre_pr.py` and
never read. All three are removed, along with the `_Gate.skip_flag` field no
gate ever set. Passing any of them now fails with argparse exit code 2.

## Reproduce

Pre-push ran pytest with a cap of 4 from 2026-08-12, then with `scaled` and a CPU
reserve of 3 from 2026-10-12, until the ADR-104 amendment of 2026-11-26 removed
the `python-tests` job. No hook sets the cap now, so the first command is an
on-demand run.
The `ai-agents-config-catalog` rows for `AI_AGENTS_PYTEST_WORKER_CAP` and
`AI_AGENTS_PYTEST_CPU_RESERVE` state the current contract.

```bash
AI_AGENTS_PYTEST_WORKER_CAP=4 uv run --frozen python scripts/validation/git_hook_policy.py pytest
SKIP_AUTOFIX=1 uv run --frozen python scripts/validation/pre_pr.py   # per-gate times print at the end
```

Refs issue #4710 (hook latency), issue #5066 (fast-fail staging).
