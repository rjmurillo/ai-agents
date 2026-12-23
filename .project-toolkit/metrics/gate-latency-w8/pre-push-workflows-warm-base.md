# Gate latency: pre-push (workflows)

- Commit: `d9fb5502688b2df26e77de609cb4ca8e2fd8570b`
- Captured at: `2026-12-23T10:53:51.558527+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 2.10, 3.60, 4.01 (1/5/15 min); 0.04 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set8 d9fb5502688b2df26e77de609cb4ca8e2fd8570b refs/heads/w8/base-workflows-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 205.807 | 205.613 | 205.491 |
| additions-advisory | job | 5 | 0.230 | 0.210 | 0.180 |
| bot-cascade-advisory | job | 5 | 0.770 | 0.670 | 0.620 |
| branch-config-prune-report | job | 5 | 0.260 | 0.250 | 0.240 |
| branch-context-policy | job | 5 | 0.250 | 0.230 | 0.190 |
| dash-prohibition | job | 5 | 0.840 | 0.720 | 0.710 |
| group (4) | group total (sum) | 5 | 0.470 | 0.470 | 0.460 |
| group (5) | group total (sum) | 5 | 26.100 | 25.950 | 25.750 |
| group (7) | group total (sum) | 5 | 190.410 | 190.020 | 189.880 |
| import-boundaries | job | 5 | 0.450 | 0.430 | 0.430 |
| mutation-safety | job | 5 | 0.090 | 0.090 | 0.080 |
| path-normalization | job | 5 | 5.140 | 5.100 | 5.030 |
| placeholder-identity | job | 5 | 0.260 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.080 | 0.070 |
| pre-pr-validation | job | 5 | 182.340 | 182.090 | 181.920 |
| push-ref-staleness | job | 5 | 0.510 | 0.450 | 0.380 |
| python-unreachable-statements | job | 5 | 18.620 | 18.550 | 18.320 |
| python-unused-arguments | job | 5 | 0.870 | 0.850 | 0.830 |
| repair-packed-refs | job | 5 | 0.080 | 0.070 | 0.060 |
| repo-health | job | 5 | 0.070 | 0.070 | 0.060 |
| security-scan | job | 5 | 3.850 | 3.720 | 3.710 |
| security-suppression-policy | job | 5 | 0.210 | 0.210 | 0.210 |
| workflow-local-run | job | 5 | 0.360 | 0.330 | 0.320 |
| worktree-gc-report | job | 5 | 6.580 | 6.520 | 6.430 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 205.722 | 205.560 | 23 | False | 0 | 6.15 | 2.10 |
| 1 | 0 | complete | 205.613 | 205.450 | 23 | False | 0 | 3.57 | 1.96 |
| 2 | 0 | complete | 205.807 | 205.650 | 23 | False | 0 | 4.39 | 1.55 |
| 3 | 0 | complete | 205.491 | 205.330 | 23 | False | 0 | 4.23 | 1.86 |
| 4 | 0 | complete | 205.613 | 205.460 | 23 | False | 0 | 5.65 | 2.07 |

