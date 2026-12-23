# Gate latency: pre-push (python)

- Commit: `653136c8d32668520f0a6a6d1fad2a2e0d068f99`
- Captured at: `2026-12-23T11:18:04.378555+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 3.16, 4.41, 4.11 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set8 653136c8d32668520f0a6a6d1fad2a2e0d068f99 refs/heads/w8/base-python-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 179.954 | 178.685 | 178.207 |
| additions-advisory | job | 3 | 0.240 | 0.210 | 0.190 |
| bot-cascade-advisory | job | 3 | 0.670 | 0.660 | 0.660 |
| branch-config-prune-report | job | 3 | 0.280 | 0.270 | 0.240 |
| branch-context-policy | job | 3 | 0.240 | 0.220 | 0.210 |
| dash-prohibition | job | 3 | 0.790 | 0.710 | 0.670 |
| group (4) | group total (sum) | 3 | 0.470 | 0.460 | 0.460 |
| group (5) | group total (sum) | 3 | 26.640 | 26.170 | 25.990 |
| group (7) | group total (sum) | 3 | 166.270 | 163.970 | 163.540 |
| import-boundaries | job | 3 | 0.470 | 0.460 | 0.460 |
| mutation-safety | job | 3 | 0.090 | 0.090 | 0.080 |
| path-normalization | job | 3 | 5.140 | 5.130 | 5.100 |
| placeholder-identity | job | 3 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.120 | 0.110 | 0.090 |
| pre-pr-validation | job | 3 | 155.790 | 155.330 | 154.920 |
| push-ref-staleness | job | 3 | 0.440 | 0.420 | 0.420 |
| python-lint-advisory | job | 3 | 0.200 | 0.160 | 0.150 |
| python-type-check | job | 3 | 0.910 | 0.850 | 0.850 |
| python-unreachable-statements | job | 3 | 19.100 | 18.740 | 18.620 |
| python-unused-arguments | job | 3 | 0.830 | 0.820 | 0.800 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.060 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.810 | 3.390 | 3.350 |
| security-suppression-policy | job | 3 | 0.210 | 0.210 | 0.210 |
| worktree-gc-report | job | 3 | 8.190 | 6.500 | 6.500 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 178.685 | 178.530 | 24 | False | 0 | 6.23 | 3.16 |
| 1 | 0 | complete | 179.954 | 179.790 | 24 | False | 0 | 5.94 | 2.31 |
| 2 | 0 | complete | 178.207 | 178.060 | 24 | False | 0 | 5.55 | 1.74 |

