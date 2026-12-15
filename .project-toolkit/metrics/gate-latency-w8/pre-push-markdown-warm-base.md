# Gate latency: pre-push (markdown)

- Commit: `8ce2d79728763567781d2c5070ac2f8cef22c551`
- Captured at: `2026-12-15T22:30:08.569756+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.35, 4.54, 5.60 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown 8ce2d79728763567781d2c5070ac2f8cef22c551 refs/heads/w8/base-markdown 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 161.105 | 148.947 | 148.618 |
| additions-advisory | job | 5 | 0.200 | 0.190 | 0.180 |
| bot-cascade-advisory | job | 5 | 1.210 | 0.690 | 0.620 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.230 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 2.230 | 0.810 | 0.720 |
| group (4) | group total (sum) | 5 | 0.450 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 26.170 | 24.690 | 24.580 |
| group (7) | group total (sum) | 5 | 147.150 | 134.980 | 134.120 |
| import-boundaries | job | 5 | 0.410 | 0.380 | 0.370 |
| mutation-safety | job | 5 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 5 | 4.750 | 4.690 | 4.670 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.080 | 0.070 |
| pre-pr-validation | job | 5 | 140.680 | 129.160 | 128.430 |
| push-ref-staleness | job | 5 | 1.380 | 1.210 | 0.480 |
| python-unreachable-statements | job | 5 | 17.790 | 17.760 | 17.660 |
| python-unused-arguments | job | 5 | 0.800 | 0.780 | 0.750 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.540 | 0.530 | 0.530 |
| security-suppression-policy | job | 5 | 0.200 | 0.190 | 0.190 |
| worktree-gc-report | job | 5 | 5.530 | 4.770 | 4.670 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 148.618 | 148.480 | 22 | False | 0 | 10.08 | 3.35 |
| 1 | 0 | complete | 148.947 | 148.810 | 22 | False | 0 | 4.84 | 2.58 |
| 2 | 0 | complete | 161.105 | 160.970 | 22 | False | 0 | 7.32 | 9.14 |
| 3 | 0 | complete | 158.794 | 158.650 | 22 | False | 0 | 15.16 | 8.79 |
| 4 | 0 | complete | 148.745 | 148.610 | 22 | False | 0 | 13.91 | 3.27 |

