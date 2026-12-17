# Gate latency: pre-push (workflows)

- Commit: `02af08e55191077ac2c2ca29e5c4dcdb6019d096`
- Captured at: `2026-12-17T12:35:52.907060+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.32, 2.14, 2.14 (1/5/15 min); 0.03 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set4 02af08e55191077ac2c2ca29e5c4dcdb6019d096 refs/heads/w8/head-workflows-set4 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
```

## Change class

- `workflows`: `.github/workflows/pytest.yml`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=5 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 5 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 5 | 154.346 | 82.529 | 81.715 |
| additions-advisory | job | 5 | 0.220 | 0.200 | 0.190 |
| bot-cascade-advisory | job | 5 | 90.290 | 1.030 | 0.610 |
| branch-config-prune-report | job | 5 | 0.210 | 0.190 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 5.440 | 1.160 | 0.900 |
| group (4) | group total (sum) | 5 | 0.490 | 0.480 | 0.470 |
| group (5) | group total (sum) | 5 | 29.030 | 25.000 | 24.430 |
| group (7) | group total (sum) | 5 | 224.450 | 64.330 | 62.140 |
| import-boundaries | job | 5 | 0.380 | 0.360 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.870 | 4.660 | 4.570 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.090 | 0.090 | 0.060 |
| pre-pr-validation | job | 5 | 128.140 | 56.010 | 55.380 |
| push-ref-staleness | job | 5 | 0.630 | 0.460 | 0.420 |
| python-unreachable-statements | job | 5 | 17.550 | 17.510 | 17.300 |
| python-unused-arguments | job | 5 | 0.770 | 0.760 | 0.750 |
| repair-packed-refs | job | 5 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 7.880 | 7.460 | 7.370 |
| security-suppression-policy | job | 5 | 0.240 | 0.220 | 0.220 |
| workflow-local-run | job | 5 | 0.350 | 0.340 | 0.320 |
| worktree-gc-report | job | 5 | 7.580 | 5.200 | 4.250 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 154.346 | 154.220 | 23 | False | 0 | 1.41 | 1.32 |
| 1 | 0 | complete | 153.864 | 153.740 | 23 | False | 0 | 1.38 | 1.49 |
| 2 | 0 | complete | 81.879 | 81.750 | 23 | False | 0 | 1.85 | 7.49 |
| 3 | 0 | complete | 81.715 | 81.590 | 23 | False | 0 | 2.30 | 7.94 |
| 4 | 0 | complete | 82.529 | 82.410 | 23 | False | 0 | 1.60 | 2.97 |
