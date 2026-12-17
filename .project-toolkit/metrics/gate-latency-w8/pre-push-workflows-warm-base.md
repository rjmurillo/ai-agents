# Gate latency: pre-push (workflows)

- Commit: `6c94249556787a3850418c1b0047d3a50dcbda72`
- Captured at: `2026-12-17T12:33:18.079840+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.41, 2.06, 2.09 (1/5/15 min); 0.03 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set4 6c94249556787a3850418c1b0047d3a50dcbda72 refs/heads/w8/base-workflows-set4 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 417.325 | 282.752 | 192.863 |
| additions-advisory | job | 5 | 0.210 | 0.200 | 0.190 |
| bot-cascade-advisory | job | 5 | 90.270 | 0.920 | 0.630 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.220 | 0.220 | 0.190 |
| dash-prohibition | job | 5 | 5.250 | 0.810 | 0.670 |
| group (4) | group total (sum) | 5 | 0.450 | 0.450 | 0.440 |
| group (5) | group total (sum) | 5 | 28.890 | 24.310 | 24.100 |
| group (7) | group total (sum) | 5 | 491.350 | 266.550 | 176.180 |
| import-boundaries | job | 5 | 0.420 | 0.390 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.660 | 4.630 | 4.550 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.240 |
| planning-artifacts | job | 5 | 0.080 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 394.840 | 260.050 | 169.990 |
| push-ref-staleness | job | 5 | 1.020 | 0.580 | 0.440 |
| python-unreachable-statements | job | 5 | 17.570 | 17.390 | 17.220 |
| python-unused-arguments | job | 5 | 0.820 | 0.750 | 0.730 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 4.630 | 3.630 | 3.540 |
| security-suppression-policy | job | 5 | 0.200 | 0.200 | 0.200 |
| workflow-local-run | job | 5 | 0.330 | 0.310 | 0.300 |
| worktree-gc-report | job | 5 | 5.520 | 4.730 | 4.250 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 417.325 | 417.200 | 23 | False | 0 | 2.47 | 1.41 |
| 1 | 0 | complete | 414.455 | 414.330 | 23 | False | 0 | 1.32 | 1.38 |
| 2 | 0 | complete | 282.752 | 282.630 | 23 | False | 0 | 3.05 | 3.59 |
| 3 | 0 | complete | 192.863 | 192.730 | 23 | False | 0 | 7.49 | 2.30 |
| 4 | 0 | complete | 193.790 | 193.670 | 23 | False | 0 | 7.94 | 1.60 |
