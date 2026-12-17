---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: superseded
---

# Stage and gate times of the paired pre-push runs for workstream W8

These historical times cover the second set, before the lock fix in
`7c4e633dfa` (2026-12-16). The second set ran on 2026-12-16 UTC. Arm A used `2638cc2d8e` and arm B
used `ca6a89434d` (both 2026-12-15). See `gate-latency-w8-results.md`
for exclusions, host load and whole-hook times.

## Stages of the hook

A stage is one lefthook job. Shares use the sum of the job medians for
each arm. Jobs overlap, so the sum can exceed the wall clock. The reports
in `gate-latency-w8/` give every stage, including cold Python runs.

The largest drop in the warm Python sample was in `pre-pr-validation`.
Its median fell from 146.4 s to 29.7 s over 20 kept pairs on 2026-12-16.
The same job took 55.7 s in arm B of the workflow sample.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 146.4 | 81% | 29.7 | 43% |
| `python-unreachable-statements` | 17.7 | 10% | 17.6 | 25% |
| `worktree-gc-report` | 4.7 | 3% | 5.5 | 8% |
| `path-normalization` | 4.7 | 3% | 4.7 | 7% |
| `security-scan` | 3.2 | 2% | 6.6 | 10% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| 13 stages under 0.5 s in both arms | 2.6 | 1% | 2.7 | 4% |
| Sum of the stage medians | 181.5 | 100% | 69.2 | 100% |
| The hook, wall clock p50 | 168.4 | | 55.2 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 130.2 | 80% | 28.4 | 42% |
| `python-unreachable-statements` | 17.9 | 11% | 17.9 | 26% |
| `worktree-gc-report` | 5.0 | 3% | 5.5 | 8% |
| `path-normalization` | 4.7 | 3% | 4.8 | 7% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| `security-scan` | 0.5 | 0% | 6.6 | 10% |
| 11 stages under 0.5 s in both arms | 2.2 | 1% | 2.2 | 3% |
| Sum of the stage medians | 162.7 | 100% | 67.8 | 100% |
| The hook, wall clock p50 | 149.9 | | 54.1 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 171.2 | 83% | 55.7 | 59% |
| `python-unreachable-statements` | 17.6 | 9% | 17.6 | 18% |
| `worktree-gc-report` | 4.8 | 2% | 5.5 | 6% |
| `path-normalization` | 4.7 | 2% | 4.7 | 5% |
| `security-scan` | 3.6 | 2% | 6.9 | 7% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.6 | 1% |
| 12 stages under 0.5 s in both arms | 2.5 | 1% | 2.5 | 3% |
| Sum of the stage medians | 206.4 | 100% | 95.2 | 100% |
| The hook, wall clock p50 | 193.6 | | 81.5 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
all 137 gates measured on 2026-12-16. The table lists the 12 slowest
by the arm A median on warm Python runs.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 20.9 | 22.5 |
| Plugin-Root Interpreter | 16.0 | 16.2 |
| Skill Contract Tests | 9.0 | 9.2 |
| Markdown Link Resolution | 6.4 | 6.6 |
| Subprocess Encoding Convention | 4.3 | 5.3 |
| Duplicate Test Helper Detection | 4.2 | 5.3 |
| Vendor Portability | 4.1 | 4.2 |
| Documented Interpreter Portability | 4.0 | 4.2 |
| Doc Accuracy Same-PR (advisory) | 4.0 | 10.5 |
| Closure Manifest (advisory) | 3.8 | 3.9 |
| Skill Script Portability | 3.6 | 3.6 |
| Index Line Endings | 3.4 | 4.0 |

The sum of individual gate medians rose from 145.4 s to 168.9 s on
2026-12-16. Running gates concurrently reduced elapsed time. It did
not reduce total work. The Doc Accuracy Same-PR median rose from 4.0 s
to 10.5 s. Citation Freshness took 22.5 s in arm B, the largest single
gate median in the Python sample.
