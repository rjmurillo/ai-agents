# Gate latency: pre-push (python)

- Commit: `a21812159c9d67c78b995fa019a627d6ca42b7cf`
- Captured at: `2026-12-17T18:03:41.507842+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 8.35, 6.63, 4.87 (1/5/15 min); 0.17 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set5 a21812159c9d67c78b995fa019a627d6ca42b7cf refs/heads/w8/base-python-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 172.394 | 172.082 | 170.796 |
| additions-advisory | job | 3 | 0.260 | 0.210 | 0.200 |
| bot-cascade-advisory | job | 3 | 0.710 | 0.680 | 0.630 |
| branch-config-prune-report | job | 3 | 0.240 | 0.230 | 0.190 |
| branch-context-policy | job | 3 | 0.270 | 0.260 | 0.200 |
| dash-prohibition | job | 3 | 0.860 | 0.770 | 0.750 |
| group (4) | group total (sum) | 3 | 0.510 | 0.470 | 0.450 |
| group (5) | group total (sum) | 3 | 27.680 | 25.010 | 24.560 |
| group (7) | group total (sum) | 3 | 156.920 | 154.780 | 154.730 |
| import-boundaries | job | 3 | 0.510 | 0.430 | 0.370 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 3 | 5.290 | 4.890 | 4.840 |
| placeholder-identity | job | 3 | 0.290 | 0.260 | 0.250 |
| planning-artifacts | job | 3 | 0.110 | 0.090 | 0.090 |
| pre-pr-validation | job | 3 | 150.490 | 147.350 | 147.280 |
| push-ref-staleness | job | 3 | 1.460 | 0.470 | 0.430 |
| python-lint-advisory | job | 3 | 0.170 | 0.140 | 0.130 |
| python-type-check | job | 3 | 1.000 | 0.870 | 0.870 |
| python-unreachable-statements | job | 3 | 19.790 | 17.730 | 17.490 |
| python-unused-arguments | job | 3 | 0.950 | 0.800 | 0.750 |
| repair-packed-refs | job | 3 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.620 | 3.520 | 3.200 |
| security-suppression-policy | job | 3 | 0.220 | 0.220 | 0.200 |
| worktree-gc-report | job | 3 | 5.300 | 5.140 | 4.350 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 170.796 | 170.670 | 24 | False | 0 | 8.26 | 8.35 |
| 1 | 0 | complete | 172.082 | 171.950 | 24 | False | 0 | 13.98 | 5.68 |
| 2 | 0 | complete | 172.394 | 172.270 | 24 | False | 0 | 15.50 | 12.69 |
