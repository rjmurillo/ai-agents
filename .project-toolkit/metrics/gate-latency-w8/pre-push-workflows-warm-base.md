# Gate latency: pre-push (workflows)

- Commit: `5d3ee9398d754c4744107ba3f1e4970b0b15a476`
- Captured at: `2026-12-24T13:48:44.846515+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 2.99, 9.27, 11.74 (1/5/15 min); 0.06 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set10 5d3ee9398d754c4744107ba3f1e4970b0b15a476 refs/heads/w8/base-workflows-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 216.487 | 210.958 | 208.289 |
| additions-advisory | job | 5 | 0.220 | 0.210 | 0.200 |
| bot-cascade-advisory | job | 5 | 0.680 | 0.660 | 0.620 |
| branch-config-prune-report | job | 5 | 0.280 | 0.260 | 0.250 |
| branch-context-policy | job | 5 | 0.240 | 0.240 | 0.200 |
| dash-prohibition | job | 5 | 0.810 | 0.680 | 0.640 |
| group (4) | group total (sum) | 5 | 0.490 | 0.470 | 0.470 |
| group (5) | group total (sum) | 5 | 26.550 | 26.310 | 26.000 |
| group (7) | group total (sum) | 5 | 201.540 | 195.470 | 192.920 |
| import-boundaries | job | 5 | 0.490 | 0.430 | 0.410 |
| mutation-safety | job | 5 | 0.090 | 0.090 | 0.080 |
| path-normalization | job | 5 | 5.260 | 5.170 | 5.070 |
| placeholder-identity | job | 5 | 0.270 | 0.260 | 0.260 |
| planning-artifacts | job | 5 | 0.080 | 0.080 | 0.070 |
| pre-pr-validation | job | 5 | 192.010 | 186.560 | 184.110 |
| push-ref-staleness | job | 5 | 0.480 | 0.450 | 0.400 |
| python-unreachable-statements | job | 5 | 18.900 | 18.860 | 18.680 |
| python-unused-arguments | job | 5 | 0.870 | 0.840 | 0.830 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 4.330 | 4.260 | 4.200 |
| security-suppression-policy | job | 5 | 0.220 | 0.210 | 0.210 |
| workflow-local-run | job | 5 | 0.350 | 0.350 | 0.310 |
| worktree-gc-report | job | 5 | 8.230 | 7.320 | 7.220 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 210.339 | 210.170 | 23 | False | 0 | 15.44 | 2.99 |
| 1 | 0 | complete | 208.289 | 208.140 | 23 | False | 0 | 5.27 | 3.62 |
| 2 | 0 | complete | 211.798 | 211.650 | 23 | False | 0 | 2.19 | 6.24 |
| 3 | 0 | complete | 210.958 | 210.800 | 23 | False | 0 | 6.79 | 13.48 |
| 4 | 0 | complete | 216.487 | 216.330 | 23 | False | 0 | 15.88 | 10.75 |

