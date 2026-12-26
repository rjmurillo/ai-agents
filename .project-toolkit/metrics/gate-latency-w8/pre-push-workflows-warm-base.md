# Gate latency: pre-push (workflows)

- Commit: `098b5cc7f923f838eb8c0406d1c739695b12132e`
- Captured at: `2026-12-25T20:33:11.954339+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 25.01, 23.94, 46.34 (1/5/15 min); 0.52 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set11 098b5cc7f923f838eb8c0406d1c739695b12132e refs/heads/w8/base-workflows-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 265.690 | 228.896 | 224.474 |
| additions-advisory | job | 5 | 0.220 | 0.220 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.690 | 0.660 | 0.610 |
| branch-config-prune-report | job | 5 | 0.270 | 0.260 | 0.240 |
| branch-context-policy | job | 5 | 0.250 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 0.730 | 0.710 | 0.640 |
| group (4) | group total (sum) | 5 | 0.520 | 0.480 | 0.480 |
| group (5) | group total (sum) | 5 | 30.360 | 27.300 | 26.950 |
| group (7) | group total (sum) | 5 | 249.980 | 213.330 | 206.560 |
| import-boundaries | job | 5 | 0.530 | 0.510 | 0.460 |
| mutation-safety | job | 5 | 0.090 | 0.090 | 0.080 |
| path-normalization | job | 5 | 6.000 | 5.430 | 5.120 |
| placeholder-identity | job | 5 | 0.290 | 0.260 | 0.260 |
| planning-artifacts | job | 5 | 0.100 | 0.090 | 0.060 |
| pre-pr-validation | job | 5 | 240.590 | 203.400 | 196.890 |
| push-ref-staleness | job | 5 | 0.540 | 0.450 | 0.370 |
| python-unreachable-statements | job | 5 | 21.800 | 19.800 | 19.490 |
| python-unused-arguments | job | 5 | 0.970 | 0.860 | 0.800 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.070 | 0.060 |
| security-scan | job | 5 | 4.570 | 4.450 | 4.300 |
| security-suppression-policy | job | 5 | 0.230 | 0.220 | 0.220 |
| workflow-local-run | job | 5 | 0.370 | 0.350 | 0.340 |
| worktree-gc-report | job | 5 | 15.460 | 8.430 | 7.950 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 224.474 | 224.330 | 23 | False | 0 | 15.13 | 25.01 |
| 1 | 0 | complete | 226.274 | 226.120 | 23 | False | 0 | 15.80 | 22.44 |
| 2 | 0 | complete | 233.216 | 233.070 | 23 | False | 0 | 15.94 | 18.97 |
| 3 | 0 | complete | 228.896 | 228.740 | 23 | False | 0 | 15.41 | 18.42 |
| 4 | 0 | complete | 265.690 | 265.550 | 23 | False | 0 | 9.99 | 24.72 |

