# Gate latency: pre-push (workflows)

- Commit: `c3983fc669fff47ef8b8fb5c8986c2c5889ea305`
- Captured at: `2026-12-16T02:40:11.370189+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.35, 2.40, 6.82 (1/5/15 min); 0.03 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows c3983fc669fff47ef8b8fb5c8986c2c5889ea305 refs/heads/w8/base-workflows 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 195.211 | 193.591 | 193.130 |
| additions-advisory | job | 5 | 0.200 | 0.200 | 0.180 |
| bot-cascade-advisory | job | 5 | 0.790 | 0.640 | 0.630 |
| branch-config-prune-report | job | 5 | 0.220 | 0.200 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.210 | 0.200 |
| dash-prohibition | job | 5 | 1.900 | 0.690 | 0.610 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 25.420 | 24.360 | 24.290 |
| group (7) | group total (sum) | 5 | 179.160 | 177.310 | 176.880 |
| import-boundaries | job | 5 | 0.400 | 0.390 | 0.350 |
| mutation-safety | job | 5 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 5 | 4.660 | 4.650 | 4.630 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.090 | 0.080 | 0.070 |
| pre-pr-validation | job | 5 | 172.430 | 171.190 | 170.740 |
| push-ref-staleness | job | 5 | 0.800 | 0.460 | 0.370 |
| python-unreachable-statements | job | 5 | 17.670 | 17.590 | 17.430 |
| python-unused-arguments | job | 5 | 0.800 | 0.770 | 0.760 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 3.760 | 3.620 | 3.520 |
| security-suppression-policy | job | 5 | 0.210 | 0.200 | 0.200 |
| workflow-local-run | job | 5 | 0.340 | 0.330 | 0.310 |
| worktree-gc-report | job | 5 | 5.230 | 4.780 | 4.760 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 193.591 | 193.460 | 23 | False | 0 | 2.28 | 1.35 |
| 1 | 0 | complete | 193.130 | 192.990 | 23 | False | 0 | 3.20 | 1.31 |
| 2 | 0 | complete | 195.211 | 195.080 | 23 | False | 0 | 2.68 | 1.21 |
| 3 | 0 | complete | 193.228 | 193.090 | 23 | False | 0 | 4.11 | 1.63 |
| 4 | 0 | complete | 193.627 | 193.490 | 23 | False | 0 | 3.78 | 1.44 |

