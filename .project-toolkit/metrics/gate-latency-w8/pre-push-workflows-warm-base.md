# Gate latency: pre-push (workflows)

- Commit: `a2ffa6c9d6e507650ce4387624054129ccf466cf`
- Captured at: `2026-12-17T22:17:22.479927+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.85, 3.47, 3.93 (1/5/15 min); 0.04 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set6b a2ffa6c9d6e507650ce4387624054129ccf466cf refs/heads/w8/base-workflows-set6b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 192.305 | 191.157 | 190.609 |
| additions-advisory | job | 5 | 0.200 | 0.200 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.770 | 0.640 | 0.610 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.220 | 0.190 |
| dash-prohibition | job | 5 | 0.730 | 0.650 | 0.630 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.440 |
| group (5) | group total (sum) | 5 | 24.280 | 24.140 | 24.060 |
| group (7) | group total (sum) | 5 | 175.280 | 174.620 | 174.010 |
| import-boundaries | job | 5 | 0.390 | 0.380 | 0.370 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.800 | 4.760 | 4.720 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.090 | 0.070 | 0.070 |
| pre-pr-validation | job | 5 | 169.670 | 169.020 | 168.470 |
| push-ref-staleness | job | 5 | 0.850 | 0.410 | 0.400 |
| python-unreachable-statements | job | 5 | 17.350 | 17.320 | 17.250 |
| python-unused-arguments | job | 5 | 0.760 | 0.730 | 0.720 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 4.210 | 3.590 | 3.540 |
| security-suppression-policy | job | 5 | 0.210 | 0.200 | 0.200 |
| workflow-local-run | job | 5 | 0.330 | 0.320 | 0.300 |
| worktree-gc-report | job | 5 | 4.370 | 4.260 | 4.140 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 190.609 | 190.490 | 23 | False | 0 | 8.30 | 1.85 |
| 1 | 0 | complete | 191.564 | 191.440 | 23 | False | 0 | 5.55 | 2.28 |
| 2 | 0 | complete | 191.157 | 191.030 | 23 | False | 0 | 2.82 | 1.82 |
| 3 | 0 | complete | 190.732 | 190.610 | 23 | False | 0 | 3.42 | 1.44 |
| 4 | 0 | complete | 192.305 | 192.180 | 23 | False | 0 | 3.40 | 3.64 |
