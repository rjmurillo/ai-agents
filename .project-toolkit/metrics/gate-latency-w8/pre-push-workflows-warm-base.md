# Gate latency: pre-push (workflows)

- Commit: `8b4879f06da3adc9a694c8d856510c16d4a31b64`
- Captured at: `2026-12-17T07:46:03.041828+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.29, 3.02, 4.14 (1/5/15 min); 0.03 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set3c 8b4879f06da3adc9a694c8d856510c16d4a31b64 refs/heads/w8/base-workflows-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 195.058 | 190.630 | 190.345 |
| additions-advisory | job | 5 | 0.210 | 0.190 | 0.180 |
| bot-cascade-advisory | job | 5 | 0.820 | 0.630 | 0.620 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.230 | 0.200 | 0.190 |
| dash-prohibition | job | 5 | 0.730 | 0.710 | 0.660 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 24.090 | 24.010 | 23.950 |
| group (7) | group total (sum) | 5 | 178.640 | 174.300 | 173.700 |
| import-boundaries | job | 5 | 0.390 | 0.370 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 5 | 4.660 | 4.620 | 4.600 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.240 |
| planning-artifacts | job | 5 | 0.080 | 0.080 | 0.070 |
| pre-pr-validation | job | 5 | 173.020 | 168.540 | 168.160 |
| push-ref-staleness | job | 5 | 0.520 | 0.420 | 0.400 |
| python-unreachable-statements | job | 5 | 17.330 | 17.260 | 17.220 |
| python-unused-arguments | job | 5 | 0.760 | 0.760 | 0.730 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 3.700 | 3.570 | 3.520 |
| security-suppression-policy | job | 5 | 0.200 | 0.200 | 0.200 |
| workflow-local-run | job | 5 | 0.350 | 0.340 | 0.320 |
| worktree-gc-report | job | 5 | 4.290 | 4.240 | 4.200 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 190.513 | 190.390 | 23 | False | 0 | 4.43 | 1.29 |
| 1 | 0 | complete | 195.058 | 194.940 | 23 | False | 0 | 2.75 | 3.18 |
| 2 | 0 | complete | 192.678 | 192.550 | 23 | False | 0 | 3.63 | 3.79 |
| 3 | 0 | complete | 190.345 | 190.220 | 23 | False | 0 | 3.98 | 1.68 |
| 4 | 0 | complete | 190.630 | 190.510 | 23 | False | 0 | 6.71 | 1.36 |
