# Gate latency: pre-push (workflows)

- Commit: `b86a5893c0c461c0c1e34606d955953a5c44a562`
- Captured at: `2026-12-17T22:18:45.121408+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 5.55, 4.28, 4.17 (1/5/15 min); 0.12 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set6b b86a5893c0c461c0c1e34606d955953a5c44a562 refs/heads/w8/head-workflows-set6b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 82.192 | 81.864 | 81.220 |
| additions-advisory | job | 5 | 0.230 | 0.210 | 0.200 |
| bot-cascade-advisory | job | 5 | 0.670 | 0.640 | 0.610 |
| branch-config-prune-report | job | 5 | 0.210 | 0.190 | 0.190 |
| branch-context-policy | job | 5 | 0.240 | 0.220 | 0.190 |
| dash-prohibition | job | 5 | 0.980 | 0.920 | 0.880 |
| group (4) | group total (sum) | 5 | 0.480 | 0.480 | 0.470 |
| group (5) | group total (sum) | 5 | 24.520 | 24.460 | 24.290 |
| group (7) | group total (sum) | 5 | 62.200 | 61.680 | 61.210 |
| import-boundaries | job | 5 | 0.400 | 0.380 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.770 | 4.740 | 4.720 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 55.690 | 55.420 | 55.050 |
| push-ref-staleness | job | 5 | 0.520 | 0.430 | 0.420 |
| python-unreachable-statements | job | 5 | 17.440 | 17.360 | 17.270 |
| python-unused-arguments | job | 5 | 0.750 | 0.740 | 0.730 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 7.880 | 7.720 | 7.690 |
| security-suppression-policy | job | 5 | 0.230 | 0.220 | 0.220 |
| workflow-local-run | job | 5 | 0.330 | 0.320 | 0.300 |
| worktree-gc-report | job | 5 | 5.280 | 4.880 | 4.770 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 82.192 | 82.070 | 23 | False | 0 | 1.85 | 5.55 |
| 1 | 0 | complete | 81.363 | 81.240 | 23 | False | 0 | 2.28 | 2.82 |
| 2 | 0 | complete | 81.220 | 81.100 | 23 | False | 0 | 1.82 | 3.42 |
| 3 | 0 | complete | 81.864 | 81.740 | 23 | False | 0 | 1.40 | 3.40 |
| 4 | 0 | complete | 81.884 | 81.760 | 23 | False | 0 | 3.43 | 3.92 |
