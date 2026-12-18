# Gate latency: pre-push (workflows)

- Commit: `cf4abde96e6e5cebd178d5bb4938058785dff0c6`
- Captured at: `2026-12-18T02:11:09.377298+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 7.90, 7.78, 8.04 (1/5/15 min); 0.16 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set7 cf4abde96e6e5cebd178d5bb4938058785dff0c6 refs/heads/w8/base-workflows-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 205.224 | 200.427 | 197.097 |
| additions-advisory | job | 5 | 0.220 | 0.210 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.680 | 0.670 | 0.640 |
| branch-config-prune-report | job | 5 | 0.220 | 0.210 | 0.180 |
| branch-context-policy | job | 5 | 0.280 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 0.730 | 0.680 | 0.670 |
| group (4) | group total (sum) | 5 | 0.520 | 0.470 | 0.450 |
| group (5) | group total (sum) | 5 | 26.030 | 25.080 | 24.440 |
| group (7) | group total (sum) | 5 | 188.550 | 183.570 | 180.340 |
| import-boundaries | job | 5 | 0.460 | 0.400 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.460 | 5.010 | 4.790 |
| placeholder-identity | job | 5 | 0.280 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.120 | 0.110 | 0.080 |
| pre-pr-validation | job | 5 | 182.050 | 176.960 | 174.470 |
| push-ref-staleness | job | 5 | 0.470 | 0.440 | 0.410 |
| python-unreachable-statements | job | 5 | 18.390 | 17.900 | 17.580 |
| python-unused-arguments | job | 5 | 0.870 | 0.800 | 0.740 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 3.820 | 3.730 | 3.650 |
| security-suppression-policy | job | 5 | 0.250 | 0.210 | 0.200 |
| workflow-local-run | job | 5 | 0.350 | 0.340 | 0.320 |
| worktree-gc-report | job | 5 | 5.190 | 4.970 | 4.480 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 197.097 | 196.960 | 23 | False | 0 | 6.30 | 7.90 |
| 1 | 0 | complete | 203.508 | 203.350 | 23 | False | 0 | 3.02 | 18.04 |
| 2 | 0 | complete | 205.224 | 205.070 | 23 | False | 0 | 9.08 | 5.67 |
| 3 | 0 | complete | 200.427 | 200.270 | 23 | False | 0 | 15.56 | 4.58 |
| 4 | 0 | complete | 199.684 | 199.540 | 23 | False | 0 | 7.99 | 4.98 |
