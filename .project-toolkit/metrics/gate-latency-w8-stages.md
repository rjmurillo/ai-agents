---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The third set ran on 2026-12-17 UTC. Arm A used `90008e0fa2` and arm B
used `dcbacc2a4b` (2026-12-17). See `gate-latency-w8-results.md` for the
load record and the limits on the comparison.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of job medians within
each arm. Jobs overlap, so the sum can exceed the median elapsed time.
The warm Python median for `pre-pr-validation` fell from 143.3 s to
29.4 s over 20 pairs on 2026-12-17. The workflow fixture also starts
`workflow-local-run`. Each arm ran the same jobs for each class.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 143.3 | 81% | 29.4 | 43% |
| `python-unreachable-statements` | 17.4 | 10% | 17.4 | 25% |
| `path-normalization` | 4.6 | 3% | 4.7 | 7% |
| `worktree-gc-report` | 4.3 | 2% | 4.9 | 7% |
| `security-scan` | 3.2 | 2% | 7.0 | 10% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.6 | 1% |
| 13 stages under 0.5 s in both arms | 2.6 | 1% | 2.7 | 4% |
| Sum of the stage medians | 177.4 | 100% | 68.2 | 100% |
| The hook, wall clock p50 | 165.2 | | 55.0 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 126.1 | 80% | 28.4 | 42% |
| `python-unreachable-statements` | 17.4 | 11% | 17.2 | 26% |
| `path-normalization` | 4.7 | 3% | 4.7 | 7% |
| `worktree-gc-report` | 4.3 | 3% | 5.1 | 8% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `python-unused-arguments` | 0.7 | 0% | 0.8 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| `security-scan` | 0.5 | 0% | 7.0 | 11% |
| 11 stages under 0.5 s in both arms | 2.1 | 1% | 2.2 | 3% |
| Sum of the stage medians | 157.2 | 100% | 66.9 | 100% |
| The hook, wall clock p50 | 146.3 | | 53.9 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 168.5 | 83% | 55.7 | 59% |
| `python-unreachable-statements` | 17.3 | 9% | 17.3 | 18% |
| `path-normalization` | 4.6 | 2% | 4.6 | 5% |
| `worktree-gc-report` | 4.2 | 2% | 4.9 | 5% |
| `security-scan` | 3.6 | 2% | 7.4 | 8% |
| `python-unused-arguments` | 0.8 | 0% | 0.7 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.6 | 1% |
| 12 stages under 0.5 s in both arms | 2.4 | 1% | 2.5 | 3% |
| Sum of the stage medians | 202.8 | 100% | 94.6 | 100% |
| The hook, wall clock p50 | 190.6 | | 81.4 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
each of the 137 gates on 2026-12-17. The table gives the 12 largest
serial medians for warm Python.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 20.6 | 22.3 |
| Plugin-Root Interpreter | 16.1 | 16.2 |
| Skill Contract Tests | 9.0 | 9.1 |
| Markdown Link Resolution | 6.3 | 6.5 |
| Subprocess Encoding Convention | 4.3 | 5.2 |
| Duplicate Test Helper Detection | 4.2 | 5.2 |
| Vendor Portability | 4.1 | 4.1 |
| Doc Accuracy Same-PR (advisory) | 3.8 | 11.1 |
| Closure Manifest (advisory) | 3.7 | 3.8 |
| Skill Script Portability | 3.5 | 3.6 |
| Documented Interpreter Portability | 3.4 | 3.5 |
| Index Line Endings | 3.3 | 3.9 |

On 2026-12-17 the sum of the gate medians rose from 142.3 s to 165.8 s.
The parallel run saved elapsed time by overlapping work. The documentation
accuracy check rose from 3.84 s to 11.06 s. The type check of changed
files rose from 0.15 s to 3.70 s. These measurements describe one host.
