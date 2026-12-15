# Gate latency: pre-push (workflows)

- Commit: `8e9ddc556891935da8d003cdd83d17c931411fea`
- Captured at: `2026-12-15T22:55:00.312682+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 12.79, 7.37, 6.91 (1/5/15 min); 0.27 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows 8e9ddc556891935da8d003cdd83d17c931411fea refs/heads/w8/head-workflows 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 85.453 | 83.209 | 81.472 |
| additions-advisory | job | 5 | 0.210 | 0.190 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.670 | 0.640 | 0.600 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.240 | 0.220 | 0.190 |
| dash-prohibition | job | 5 | 0.950 | 0.790 | 0.780 |
| group (4) | group total (sum) | 5 | 0.480 | 0.470 | 0.470 |
| group (5) | group total (sum) | 5 | 25.100 | 24.810 | 24.410 |
| group (7) | group total (sum) | 5 | 66.670 | 64.360 | 63.450 |
| import-boundaries | job | 5 | 0.420 | 0.380 | 0.370 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.750 | 4.740 | 4.680 |
| placeholder-identity | job | 5 | 0.260 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.090 | 0.080 | 0.070 |
| pre-pr-validation | job | 5 | 59.960 | 57.240 | 55.740 |
| push-ref-staleness | job | 5 | 0.440 | 0.420 | 0.380 |
| python-unreachable-statements | job | 5 | 17.970 | 17.780 | 17.470 |
| python-unused-arguments | job | 5 | 0.800 | 0.790 | 0.770 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 6.910 | 6.850 | 6.800 |
| security-suppression-policy | job | 5 | 0.220 | 0.220 | 0.220 |
| workflow-local-run | job | 5 | 0.360 | 0.350 | 0.310 |
| worktree-gc-report | job | 5 | 6.370 | 5.980 | 5.330 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 83.209 | 83.070 | 23 | False | 0 | 4.25 | 12.79 |
| 1 | 0 | complete | 82.248 | 82.110 | 23 | False | 0 | 6.85 | 11.21 |
| 2 | 0 | complete | 81.472 | 81.340 | 23 | False | 0 | 8.42 | 6.42 |
| 3 | 0 | complete | 83.964 | 83.830 | 23 | False | 0 | 3.77 | 14.81 |
| 4 | 0 | complete | 85.453 | 85.320 | 23 | False | 0 | 3.00 | 14.15 |

