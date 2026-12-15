# Gate latency: pre-push (python)

- Commit: `0bb1e6f0cd385093124379c78b5a2c92ce4842d4`
- Captured at: `2026-12-15T22:15:46.208000+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.50, 4.00, 6.66 (1/5/15 min); 0.03 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python 0bb1e6f0cd385093124379c78b5a2c92ce4842d4 refs/heads/w8/base-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 170.604 | 168.666 | 166.958 |
| additions-advisory | job | 3 | 0.230 | 0.220 | 0.200 |
| bot-cascade-advisory | job | 3 | 0.680 | 0.660 | 0.610 |
| branch-config-prune-report | job | 3 | 0.220 | 0.220 | 0.200 |
| branch-context-policy | job | 3 | 0.240 | 0.220 | 0.210 |
| dash-prohibition | job | 3 | 0.770 | 0.690 | 0.650 |
| group (4) | group total (sum) | 3 | 0.460 | 0.460 | 0.450 |
| group (5) | group total (sum) | 3 | 24.610 | 24.520 | 24.490 |
| group (7) | group total (sum) | 3 | 155.360 | 152.110 | 151.690 |
| import-boundaries | job | 3 | 0.400 | 0.390 | 0.390 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 3 | 4.720 | 4.690 | 4.650 |
| placeholder-identity | job | 3 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.100 | 0.070 | 0.070 |
| pre-pr-validation | job | 3 | 148.520 | 144.920 | 144.840 |
| push-ref-staleness | job | 3 | 0.450 | 0.410 | 0.370 |
| python-lint-advisory | job | 3 | 0.170 | 0.160 | 0.160 |
| python-type-check | job | 3 | 0.860 | 0.860 | 0.840 |
| python-unreachable-statements | job | 3 | 17.680 | 17.680 | 17.650 |
| python-unused-arguments | job | 3 | 0.800 | 0.770 | 0.770 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 4.850 | 3.230 | 3.230 |
| security-suppression-policy | job | 3 | 0.200 | 0.200 | 0.200 |
| worktree-gc-report | job | 3 | 5.150 | 4.730 | 4.720 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 166.958 | 166.820 | 24 | False | 0 | 3.88 | 1.50 |
| 1 | 0 | complete | 168.666 | 168.530 | 24 | False | 0 | 9.76 | 2.05 |
| 2 | 0 | complete | 170.604 | 170.470 | 24 | False | 0 | 11.15 | 2.78 |

