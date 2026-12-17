# Gate latency: pre-push (python)

- Commit: `7a73789aad7707c588e93dac64f83953855b19a5`
- Captured at: `2026-12-17T18:04:39.298659+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 16.67, 9.09, 5.81 (1/5/15 min); 0.35 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set5 7a73789aad7707c588e93dac64f83953855b19a5 refs/heads/w8/head-python-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=3 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 3 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 3 | 58.791 | 57.338 | 55.389 |
| additions-advisory | job | 3 | 0.250 | 0.230 | 0.230 |
| bot-cascade-advisory | job | 3 | 0.720 | 0.720 | 0.710 |
| branch-config-prune-report | job | 3 | 0.220 | 0.210 | 0.200 |
| branch-context-policy | job | 3 | 0.230 | 0.200 | 0.190 |
| dash-prohibition | job | 3 | 1.150 | 0.930 | 0.890 |
| group (4) | group total (sum) | 3 | 0.520 | 0.480 | 0.480 |
| group (5) | group total (sum) | 3 | 26.060 | 24.970 | 24.540 |
| group (7) | group total (sum) | 3 | 40.010 | 38.680 | 36.950 |
| import-boundaries | job | 3 | 0.460 | 0.390 | 0.390 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 3 | 5.080 | 4.840 | 4.780 |
| placeholder-identity | job | 3 | 0.270 | 0.260 | 0.260 |
| planning-artifacts | job | 3 | 0.100 | 0.080 | 0.080 |
| pre-pr-validation | job | 3 | 31.960 | 30.820 | 29.760 |
| push-ref-staleness | job | 3 | 0.550 | 0.430 | 0.410 |
| python-lint-advisory | job | 3 | 0.170 | 0.170 | 0.140 |
| python-type-check | job | 3 | 0.910 | 0.880 | 0.850 |
| python-unreachable-statements | job | 3 | 18.190 | 17.790 | 17.380 |
| python-unused-arguments | job | 3 | 0.860 | 0.790 | 0.770 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 7.480 | 7.220 | 7.030 |
| security-suppression-policy | job | 3 | 0.250 | 0.230 | 0.230 |
| worktree-gc-report | job | 3 | 5.820 | 5.630 | 5.050 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 57.338 | 57.210 | 24 | False | 0 | 8.35 | 16.67 |
| 1 | 0 | complete | 55.389 | 55.260 | 24 | False | 0 | 5.68 | 15.50 |
| 2 | 0 | complete | 58.791 | 58.660 | 24 | False | 0 | 14.47 | 23.33 |
