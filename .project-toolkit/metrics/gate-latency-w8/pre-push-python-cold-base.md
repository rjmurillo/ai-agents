# Gate latency: pre-push (python)

- Commit: `2513acf58adf919450e5efabc304b79baa3eb4b6`
- Captured at: `2026-12-25T22:47:02.838608+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 8.75, 17.56, 24.37 (1/5/15 min); 0.18 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set11 2513acf58adf919450e5efabc304b79baa3eb4b6 refs/heads/w8/base-python-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 194.060 | 193.360 | 192.843 |
| additions-advisory | job | 3 | 0.220 | 0.210 | 0.200 |
| bot-cascade-advisory | job | 3 | 0.760 | 0.690 | 0.680 |
| branch-config-prune-report | job | 3 | 0.280 | 0.270 | 0.250 |
| branch-context-policy | job | 3 | 0.260 | 0.260 | 0.200 |
| dash-prohibition | job | 3 | 1.060 | 0.730 | 0.670 |
| group (4) | group total (sum) | 3 | 0.520 | 0.480 | 0.480 |
| group (5) | group total (sum) | 3 | 29.920 | 28.230 | 26.270 |
| group (7) | group total (sum) | 3 | 181.970 | 180.160 | 178.690 |
| import-boundaries | job | 3 | 0.610 | 0.500 | 0.470 |
| mutation-safety | job | 3 | 0.100 | 0.090 | 0.080 |
| path-normalization | job | 3 | 5.890 | 5.150 | 5.110 |
| placeholder-identity | job | 3 | 0.290 | 0.270 | 0.260 |
| planning-artifacts | job | 3 | 0.100 | 0.090 | 0.080 |
| pre-pr-validation | job | 3 | 169.940 | 166.680 | 166.000 |
| push-ref-staleness | job | 3 | 1.490 | 0.480 | 0.400 |
| python-lint-advisory | job | 3 | 0.180 | 0.170 | 0.150 |
| python-type-check | job | 3 | 0.980 | 0.960 | 0.890 |
| python-unreachable-statements | job | 3 | 21.250 | 20.340 | 18.900 |
| python-unused-arguments | job | 3 | 1.100 | 0.830 | 0.820 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 4.200 | 4.020 | 3.950 |
| security-suppression-policy | job | 3 | 0.230 | 0.220 | 0.220 |
| worktree-gc-report | job | 3 | 11.880 | 9.840 | 9.620 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 193.360 | 193.220 | 24 | False | 0 | 14.77 | 8.75 |
| 1 | 0 | complete | 192.843 | 192.690 | 24 | False | 0 | 15.65 | 11.65 |
| 2 | 0 | complete | 194.060 | 193.910 | 24 | False | 0 | 13.94 | 21.00 |

