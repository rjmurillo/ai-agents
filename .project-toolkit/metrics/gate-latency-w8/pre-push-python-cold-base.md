# Gate latency: pre-push (python)

- Commit: `ded65aa1bae255eadb0580395a7044aa5e71172f`
- Captured at: `2026-12-24T14:22:16.927253+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 5.82, 9.87, 9.72 (1/5/15 min); 0.12 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set10 ded65aa1bae255eadb0580395a7044aa5e71172f refs/heads/w8/base-python-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 205.050 | 193.237 | 184.761 |
| additions-advisory | job | 3 | 0.250 | 0.220 | 0.220 |
| bot-cascade-advisory | job | 3 | 0.720 | 0.650 | 0.630 |
| branch-config-prune-report | job | 3 | 0.270 | 0.250 | 0.230 |
| branch-context-policy | job | 3 | 0.370 | 0.250 | 0.240 |
| dash-prohibition | job | 3 | 0.970 | 0.710 | 0.710 |
| group (4) | group total (sum) | 3 | 0.600 | 0.480 | 0.470 |
| group (5) | group total (sum) | 3 | 30.480 | 26.700 | 26.350 |
| group (7) | group total (sum) | 3 | 191.440 | 178.440 | 170.150 |
| import-boundaries | job | 3 | 0.660 | 0.480 | 0.470 |
| mutation-safety | job | 3 | 0.090 | 0.090 | 0.080 |
| path-normalization | job | 3 | 5.790 | 5.230 | 5.170 |
| placeholder-identity | job | 3 | 0.360 | 0.260 | 0.260 |
| planning-artifacts | job | 3 | 0.220 | 0.080 | 0.070 |
| pre-pr-validation | job | 3 | 181.240 | 166.440 | 160.440 |
| push-ref-staleness | job | 3 | 0.450 | 0.400 | 0.360 |
| python-lint-advisory | job | 3 | 0.200 | 0.180 | 0.150 |
| python-type-check | job | 3 | 1.050 | 0.890 | 0.880 |
| python-unreachable-statements | job | 3 | 21.170 | 19.190 | 18.790 |
| python-unused-arguments | job | 3 | 1.300 | 0.840 | 0.830 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 4.180 | 3.920 | 3.770 |
| security-suppression-policy | job | 3 | 0.240 | 0.220 | 0.220 |
| worktree-gc-report | job | 3 | 9.530 | 8.030 | 7.560 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 184.761 | 184.600 | 24 | False | 0 | 13.17 | 5.82 |
| 1 | 0 | complete | 193.237 | 193.070 | 24 | False | 0 | 14.80 | 7.89 |
| 2 | 0 | complete | 205.050 | 204.890 | 24 | False | 0 | 6.99 | 27.06 |

