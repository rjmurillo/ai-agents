# Gate latency: pre-push (workflows)

- Commit: `8b9a91a61dc68ba941a572c3701a9f457bf85149`
- Captured at: `2026-12-17T18:42:18.992862+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.61, 3.74, 4.69 (1/5/15 min); 0.08 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set5 8b9a91a61dc68ba941a572c3701a9f457bf85149 refs/heads/w8/head-workflows-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 84.007 | 81.791 | 81.137 |
| additions-advisory | job | 5 | 0.230 | 0.220 | 0.210 |
| bot-cascade-advisory | job | 5 | 0.670 | 0.650 | 0.590 |
| branch-config-prune-report | job | 5 | 0.220 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.260 | 0.220 | 0.190 |
| dash-prohibition | job | 5 | 1.020 | 0.910 | 0.880 |
| group (4) | group total (sum) | 5 | 0.510 | 0.480 | 0.470 |
| group (5) | group total (sum) | 5 | 25.420 | 24.600 | 24.450 |
| group (7) | group total (sum) | 5 | 67.950 | 61.850 | 60.760 |
| import-boundaries | job | 5 | 0.440 | 0.390 | 0.370 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.950 | 4.800 | 4.740 |
| placeholder-identity | job | 5 | 0.260 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.110 | 0.090 | 0.060 |
| pre-pr-validation | job | 5 | 57.070 | 55.590 | 54.580 |
| push-ref-staleness | job | 5 | 1.060 | 0.430 | 0.390 |
| python-unreachable-statements | job | 5 | 18.040 | 17.480 | 17.280 |
| python-unused-arguments | job | 5 | 0.820 | 0.770 | 0.750 |
| repair-packed-refs | job | 5 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 7.670 | 7.470 | 7.400 |
| security-suppression-policy | job | 5 | 0.250 | 0.230 | 0.220 |
| workflow-local-run | job | 5 | 0.350 | 0.320 | 0.310 |
| worktree-gc-report | job | 5 | 9.450 | 4.920 | 4.780 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 81.137 | 81.010 | 23 | False | 0 | 2.18 | 3.61 |
| 1 | 0 | complete | 81.562 | 81.440 | 23 | False | 0 | 1.26 | 5.23 |
| 2 | 0 | complete | 83.317 | 83.190 | 23 | False | 0 | 6.59 | 9.25 |
| 3 | 0 | complete | 84.007 | 83.880 | 23 | False | 0 | 8.00 | 9.03 |
| 4 | 0 | complete | 81.791 | 81.660 | 23 | False | 0 | 7.26 | 7.53 |
