# Gate latency: pre-push (workflows)

- Commit: `69e1b8acf9e3f1131e3c640ea6900e59d66f995f`
- Captured at: `2026-12-16T02:41:33.371392+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.20, 2.84, 6.59 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows 69e1b8acf9e3f1131e3c640ea6900e59d66f995f refs/heads/w8/head-workflows 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 81.972 | 81.517 | 81.308 |
| additions-advisory | job | 5 | 0.230 | 0.220 | 0.200 |
| bot-cascade-advisory | job | 5 | 0.660 | 0.640 | 0.630 |
| branch-config-prune-report | job | 5 | 0.210 | 0.210 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.230 | 0.210 |
| dash-prohibition | job | 5 | 1.320 | 0.940 | 0.860 |
| group (4) | group total (sum) | 5 | 0.480 | 0.480 | 0.470 |
| group (5) | group total (sum) | 5 | 24.980 | 24.640 | 24.550 |
| group (7) | group total (sum) | 5 | 62.660 | 62.600 | 62.450 |
| import-boundaries | job | 5 | 0.400 | 0.380 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 4.700 | 4.670 | 4.650 |
| placeholder-identity | job | 5 | 0.260 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.080 | 0.070 | 0.060 |
| pre-pr-validation | job | 5 | 55.830 | 55.670 | 55.460 |
| push-ref-staleness | job | 5 | 0.730 | 0.400 | 0.390 |
| python-unreachable-statements | job | 5 | 17.640 | 17.570 | 17.460 |
| python-unused-arguments | job | 5 | 0.800 | 0.770 | 0.770 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 7.440 | 6.920 | 6.850 |
| security-suppression-policy | job | 5 | 0.220 | 0.220 | 0.220 |
| workflow-local-run | job | 5 | 0.360 | 0.330 | 0.300 |
| worktree-gc-report | job | 5 | 5.720 | 5.450 | 5.410 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 81.517 | 81.380 | 23 | False | 0 | 1.35 | 3.20 |
| 1 | 0 | complete | 81.308 | 81.170 | 23 | False | 0 | 1.28 | 2.68 |
| 2 | 0 | complete | 81.369 | 81.230 | 23 | False | 0 | 1.21 | 4.11 |
| 3 | 0 | complete | 81.577 | 81.440 | 23 | False | 0 | 1.63 | 3.93 |
| 4 | 0 | complete | 81.972 | 81.840 | 23 | False | 0 | 1.44 | 2.78 |

