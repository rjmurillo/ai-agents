# Gate latency: pre-push (markdown)

- Commit: `e4ee030c7a3a748b9d631a4b7bb9a00133736bbe`
- Captured at: `2026-12-24T01:21:35.453859+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 11.11, 8.82, 7.57 (1/5/15 min); 0.23 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown-set9b e4ee030c7a3a748b9d631a4b7bb9a00133736bbe refs/heads/w8/head-markdown-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
```

## Change class

- `markdown`: `README.md`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=5 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 5 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 5 | 67.366 | 65.772 | 65.003 |
| additions-advisory | job | 5 | 0.250 | 0.220 | 0.220 |
| bot-cascade-advisory | job | 5 | 0.690 | 0.660 | 0.620 |
| branch-config-prune-report | job | 5 | 0.260 | 0.250 | 0.240 |
| branch-context-policy | job | 5 | 0.240 | 0.230 | 0.210 |
| dash-prohibition | job | 5 | 1.940 | 1.330 | 1.240 |
| group (4) | group total (sum) | 5 | 0.540 | 0.520 | 0.520 |
| group (5) | group total (sum) | 5 | 27.800 | 26.950 | 26.570 |
| group (7) | group total (sum) | 5 | 45.820 | 42.850 | 42.370 |
| import-boundaries | job | 5 | 0.470 | 0.460 | 0.440 |
| mutation-safety | job | 5 | 0.100 | 0.090 | 0.080 |
| path-normalization | job | 5 | 5.540 | 5.160 | 5.150 |
| placeholder-identity | job | 5 | 0.270 | 0.270 | 0.260 |
| planning-artifacts | job | 5 | 0.130 | 0.090 | 0.070 |
| pre-pr-validation | job | 5 | 35.750 | 33.930 | 33.700 |
| push-ref-staleness | job | 5 | 1.500 | 0.450 | 0.380 |
| python-unreachable-statements | job | 5 | 19.190 | 18.570 | 18.550 |
| python-unused-arguments | job | 5 | 0.890 | 0.860 | 0.820 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.070 | 0.060 |
| security-scan | job | 5 | 11.470 | 11.260 | 10.980 |
| security-suppression-policy | job | 5 | 0.270 | 0.260 | 0.250 |
| worktree-gc-report | job | 5 | 8.890 | 7.790 | 7.530 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 67.366 | 67.210 | 22 | False | 0 | 4.17 | 11.11 |
| 1 | 0 | complete | 65.831 | 65.670 | 22 | False | 0 | 5.86 | 11.40 |
| 2 | 0 | complete | 65.003 | 64.850 | 22 | False | 0 | 5.96 | 10.13 |
| 3 | 0 | complete | 65.772 | 65.600 | 22 | False | 0 | 9.81 | 9.31 |
| 4 | 0 | complete | 65.083 | 64.920 | 22 | False | 0 | 3.51 | 6.40 |

