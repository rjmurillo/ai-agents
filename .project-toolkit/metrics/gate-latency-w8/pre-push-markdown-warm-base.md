# Gate latency: pre-push (markdown)

- Commit: `6ca93c38d788036021df9f071f8a622deb38e612`
- Captured at: `2026-12-17T18:18:53.264750+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.23, 7.22, 7.63 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown-set5 6ca93c38d788036021df9f071f8a622deb38e612 refs/heads/w8/base-markdown-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 147.704 | 145.828 | 144.794 |
| additions-advisory | job | 5 | 0.200 | 0.190 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.690 | 0.640 | 0.600 |
| branch-config-prune-report | job | 5 | 0.200 | 0.190 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.210 | 0.200 |
| dash-prohibition | job | 5 | 1.140 | 0.700 | 0.670 |
| group (4) | group total (sum) | 5 | 0.450 | 0.440 | 0.430 |
| group (5) | group total (sum) | 5 | 25.120 | 24.230 | 24.110 |
| group (7) | group total (sum) | 5 | 133.610 | 132.140 | 131.250 |
| import-boundaries | job | 5 | 0.430 | 0.380 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 5 | 4.950 | 4.790 | 4.740 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.240 |
| planning-artifacts | job | 5 | 0.090 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 127.920 | 126.840 | 125.700 |
| push-ref-staleness | job | 5 | 0.560 | 0.460 | 0.420 |
| python-unreachable-statements | job | 5 | 17.970 | 17.390 | 17.250 |
| python-unused-arguments | job | 5 | 0.810 | 0.750 | 0.730 |
| repair-packed-refs | job | 5 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.550 | 0.530 | 0.530 |
| security-suppression-policy | job | 5 | 0.190 | 0.190 | 0.190 |
| worktree-gc-report | job | 5 | 4.670 | 4.360 | 4.310 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 145.828 | 145.710 | 22 | False | 0 | 7.54 | 3.23 |
| 1 | 0 | complete | 145.868 | 145.740 | 22 | False | 0 | 4.30 | 1.58 |
| 2 | 0 | complete | 145.623 | 145.490 | 22 | False | 0 | 6.85 | 2.03 |
| 3 | 0 | complete | 144.794 | 144.670 | 22 | False | 0 | 3.38 | 2.33 |
| 4 | 0 | complete | 147.704 | 147.580 | 22 | False | 0 | 7.11 | 2.66 |
