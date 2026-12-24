# Gate latency: pre-push (python)

- Commit: `594a34806bae46eb7dcbb4ef8831e12942f851eb`
- Captured at: `2026-12-24T02:11:13.756248+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 14.28, 10.35, 8.66 (1/5/15 min); 0.30 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set9b 594a34806bae46eb7dcbb4ef8831e12942f851eb refs/heads/w8/base-python-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=3 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 3 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 3 | 187.158 | 184.746 | 181.190 |
| additions-advisory | job | 3 | 0.240 | 0.210 | 0.200 |
| bot-cascade-advisory | job | 3 | 0.900 | 0.850 | 0.750 |
| branch-config-prune-report | job | 3 | 0.300 | 0.270 | 0.250 |
| branch-context-policy | job | 3 | 0.240 | 0.220 | 0.210 |
| dash-prohibition | job | 3 | 1.000 | 0.730 | 0.690 |
| group (4) | group total (sum) | 3 | 0.480 | 0.470 | 0.470 |
| group (5) | group total (sum) | 3 | 28.570 | 26.600 | 26.370 |
| group (7) | group total (sum) | 3 | 172.630 | 171.660 | 167.250 |
| import-boundaries | job | 3 | 0.710 | 0.480 | 0.460 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 3 | 5.520 | 5.340 | 5.190 |
| placeholder-identity | job | 3 | 0.260 | 0.260 | 0.260 |
| planning-artifacts | job | 3 | 0.100 | 0.080 | 0.070 |
| pre-pr-validation | job | 3 | 162.030 | 161.230 | 157.730 |
| push-ref-staleness | job | 3 | 0.780 | 0.400 | 0.390 |
| python-lint-advisory | job | 3 | 0.180 | 0.140 | 0.140 |
| python-type-check | job | 3 | 0.910 | 0.880 | 0.830 |
| python-unreachable-statements | job | 3 | 19.950 | 18.940 | 18.820 |
| python-unused-arguments | job | 3 | 1.080 | 0.870 | 0.850 |
| repair-packed-refs | job | 3 | 0.080 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.530 | 3.390 | 3.350 |
| security-suppression-policy | job | 3 | 0.210 | 0.210 | 0.210 |
| worktree-gc-report | job | 3 | 8.270 | 8.020 | 7.210 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 187.158 | 186.990 | 24 | False | 0 | 11.42 | 14.28 |
| 1 | 0 | complete | 181.190 | 181.030 | 24 | False | 0 | 13.48 | 5.85 |
| 2 | 0 | complete | 184.746 | 184.590 | 24 | False | 0 | 15.54 | 10.37 |

