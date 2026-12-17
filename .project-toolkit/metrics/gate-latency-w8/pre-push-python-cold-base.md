# Gate latency: pre-push (python)

- Commit: `c76ad0529d4c592fae11f8867cd5b4938a0294da`
- Captured at: `2026-12-16T01:58:13.337907+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.82, 5.04, 10.66 (1/5/15 min); 0.04 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python c76ad0529d4c592fae11f8867cd5b4938a0294da refs/heads/w8/base-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 172.457 | 171.771 | 167.757 |
| additions-advisory | job | 3 | 0.230 | 0.200 | 0.180 |
| bot-cascade-advisory | job | 3 | 0.720 | 0.670 | 0.600 |
| branch-config-prune-report | job | 3 | 0.220 | 0.220 | 0.190 |
| branch-context-policy | job | 3 | 0.240 | 0.230 | 0.210 |
| dash-prohibition | job | 3 | 0.960 | 0.720 | 0.650 |
| group (4) | group total (sum) | 3 | 0.470 | 0.450 | 0.450 |
| group (5) | group total (sum) | 3 | 25.130 | 25.010 | 24.190 |
| group (7) | group total (sum) | 3 | 156.230 | 155.480 | 152.650 |
| import-boundaries | job | 3 | 0.410 | 0.380 | 0.380 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 3 | 4.850 | 4.780 | 4.700 |
| placeholder-identity | job | 3 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.100 | 0.080 | 0.060 |
| pre-pr-validation | job | 3 | 149.270 | 148.540 | 146.030 |
| push-ref-staleness | job | 3 | 1.570 | 0.450 | 0.390 |
| python-lint-advisory | job | 3 | 0.160 | 0.150 | 0.140 |
| python-type-check | job | 3 | 0.950 | 0.840 | 0.840 |
| python-unreachable-statements | job | 3 | 18.000 | 17.820 | 17.370 |
| python-unused-arguments | job | 3 | 0.840 | 0.780 | 0.770 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.720 | 3.240 | 3.180 |
| security-suppression-policy | job | 3 | 0.210 | 0.200 | 0.200 |
| worktree-gc-report | job | 3 | 4.830 | 4.760 | 4.620 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 172.457 | 172.320 | 24 | False | 0 | 6.04 | 1.82 |
| 1 | 0 | complete | 167.757 | 167.620 | 24 | False | 0 | 8.29 | 5.38 |
| 2 | 0 | complete | 171.771 | 171.630 | 24 | False | 0 | 10.88 | 4.24 |

