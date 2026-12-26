# Gate latency: pre-push (markdown)

- Commit: `782bf331884749bbbad11e6d690c278131016950`
- Captured at: `2026-12-25T02:16:06.693799+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 31.88, 20.46, 19.39 (1/5/15 min); 0.66 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown-set11 782bf331884749bbbad11e6d690c278131016950 refs/heads/w8/head-markdown-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 88.524 | 68.923 | 68.774 |
| additions-advisory | job | 5 | 0.240 | 0.230 | 0.230 |
| bot-cascade-advisory | job | 5 | 0.680 | 0.660 | 0.600 |
| branch-config-prune-report | job | 5 | 0.260 | 0.240 | 0.240 |
| branch-context-policy | job | 5 | 0.300 | 0.230 | 0.200 |
| dash-prohibition | job | 5 | 1.840 | 1.380 | 1.360 |
| group (4) | group total (sum) | 5 | 0.640 | 0.530 | 0.530 |
| group (5) | group total (sum) | 5 | 36.360 | 27.100 | 27.060 |
| group (7) | group total (sum) | 5 | 58.650 | 45.390 | 44.760 |
| import-boundaries | job | 5 | 0.710 | 0.460 | 0.420 |
| mutation-safety | job | 5 | 0.090 | 0.080 | 0.080 |
| path-normalization | job | 5 | 6.710 | 5.170 | 5.160 |
| placeholder-identity | job | 5 | 0.330 | 0.270 | 0.270 |
| planning-artifacts | job | 5 | 0.130 | 0.090 | 0.070 |
| pre-pr-validation | job | 5 | 47.550 | 35.830 | 35.450 |
| push-ref-staleness | job | 5 | 0.540 | 0.420 | 0.380 |
| python-unreachable-statements | job | 5 | 25.340 | 18.970 | 18.930 |
| python-unused-arguments | job | 5 | 1.330 | 0.840 | 0.800 |
| repair-packed-refs | job | 5 | 0.080 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 14.200 | 12.970 | 12.770 |
| security-suppression-policy | job | 5 | 0.310 | 0.260 | 0.260 |
| worktree-gc-report | job | 5 | 9.950 | 8.400 | 8.170 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 88.524 | 88.340 | 22 | False | 0 | 15.72 | 31.88 |
| 1 | 0 | complete | 69.219 | 69.060 | 22 | False | 0 | 9.68 | 9.30 |
| 2 | 0 | complete | 68.800 | 68.650 | 22 | False | 0 | 3.51 | 5.77 |
| 3 | 0 | complete | 68.923 | 68.770 | 22 | False | 0 | 3.92 | 5.45 |
| 4 | 0 | complete | 68.774 | 68.620 | 22 | False | 0 | 2.44 | 6.25 |

