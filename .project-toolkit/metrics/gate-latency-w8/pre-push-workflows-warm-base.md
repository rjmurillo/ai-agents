# Gate latency: pre-push (workflows)

- Commit: `4d52077ba58d8748f6b8503f6cbb5fe93195ed42`
- Captured at: `2026-12-17T18:40:57.407985+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 2.18, 3.48, 4.70 (1/5/15 min); 0.05 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set5 4d52077ba58d8748f6b8503f6cbb5fe93195ed42 refs/heads/w8/base-workflows-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 196.885 | 195.712 | 192.107 |
| additions-advisory | job | 5 | 0.200 | 0.190 | 0.180 |
| bot-cascade-advisory | job | 5 | 1.040 | 0.640 | 0.620 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.250 | 0.200 | 0.190 |
| dash-prohibition | job | 5 | 0.810 | 0.690 | 0.650 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.440 |
| group (5) | group total (sum) | 5 | 25.130 | 24.520 | 24.210 |
| group (7) | group total (sum) | 5 | 179.900 | 179.190 | 175.490 |
| import-boundaries | job | 5 | 0.420 | 0.380 | 0.380 |
| mutation-safety | job | 5 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 5 | 4.910 | 4.780 | 4.710 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.100 | 0.080 |
| pre-pr-validation | job | 5 | 173.890 | 173.290 | 169.900 |
| push-ref-staleness | job | 5 | 0.480 | 0.440 | 0.360 |
| python-unreachable-statements | job | 5 | 18.040 | 17.530 | 17.290 |
| python-unused-arguments | job | 5 | 0.810 | 0.750 | 0.740 |
| repair-packed-refs | job | 5 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 3.910 | 3.600 | 3.530 |
| security-suppression-policy | job | 5 | 0.210 | 0.200 | 0.200 |
| workflow-local-run | job | 5 | 0.350 | 0.330 | 0.320 |
| worktree-gc-report | job | 5 | 4.630 | 4.500 | 4.250 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 192.847 | 192.720 | 23 | False | 0 | 6.31 | 2.18 |
| 1 | 0 | complete | 192.107 | 191.980 | 23 | False | 0 | 3.61 | 1.26 |
| 2 | 0 | complete | 195.712 | 195.580 | 23 | False | 0 | 5.23 | 6.59 |
| 3 | 0 | complete | 195.854 | 195.730 | 23 | False | 0 | 9.25 | 8.00 |
| 4 | 0 | complete | 196.885 | 196.760 | 23 | False | 0 | 9.03 | 7.26 |
