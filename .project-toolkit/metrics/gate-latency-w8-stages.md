---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The fourth set ran on 2026-12-17 UTC. Arm A used `cff9edab67` and arm B
used `0f61ca1104` (2026-12-17). See `gate-latency-w8-results.md` for the
load record and the limits on the comparison. Two server restarts split
the workflow sample across three sessions, including a stop inside pair 3.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job p50 values within
each arm. Jobs overlap, so the sum can exceed the median elapsed time.
On 2026-12-17 the nearest-rank p50 values for `pre-pr-validation` across the 20 warm
Python pairs were 145.2 s for A and 29.6 s for B. Each arm ran the
same jobs for each class.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 145.2 | 81% | 29.6 | 43% |
| `python-unreachable-statements` | 17.5 | 10% | 17.6 | 25% |
| `path-normalization` | 4.7 | 3% | 4.7 | 7% |
| `worktree-gc-report` | 4.4 | 2% | 5.1 | 7% |
| `security-scan` | 3.2 | 2% | 7.1 | 10% |
| `python-unused-arguments` | 0.7 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 13 stages under 0.5 s in both arms | 2.7 | 1% | 2.7 | 4% |
| Sum of the stage p50 values | 179.7 | 100% | 69.1 | 100% |
| The hook, wall clock p50 | 167.4 | | 55.7 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 348.6 | 74% | 126.5 | 49% |
| `bot-cascade-advisory` | 90.2 | 19% | 90.2 | 35% |
| `python-unreachable-statements` | 17.3 | 4% | 17.3 | 7% |
| `dash-prohibition` | 5.2 | 1% | 5.4 | 2% |
| `path-normalization` | 4.6 | 1% | 4.6 | 2% |
| `worktree-gc-report` | 4.2 | 1% | 4.0 | 2% |
| `python-unused-arguments` | 0.7 | 0% | 0.7 | 0% |
| `security-scan` | 0.5 | 0% | 6.9 | 3% |
| 11 stages under 0.5 s in both arms | 2.1 | 0% | 2.2 | 1% |
| Sum of the stage p50 values | 473.6 | 100% | 258.0 | 100% |
| The hook, wall clock p50 | 367.6 | | 152.0 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 260.1 | 88% | 56.0 | 58% |
| `python-unreachable-statements` | 17.4 | 6% | 17.5 | 18% |
| `worktree-gc-report` | 4.7 | 2% | 5.2 | 5% |
| `path-normalization` | 4.6 | 2% | 4.7 | 5% |
| `security-scan` | 3.6 | 1% | 7.5 | 8% |
| `bot-cascade-advisory` | 0.9 | 0% | 1.0 | 1% |
| `dash-prohibition` | 0.8 | 0% | 1.2 | 1% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `push-ref-staleness` | 0.6 | 0% | 0.5 | 0% |
| 11 stages under 0.5 s in both arms | 2.0 | 1% | 2.1 | 2% |
| Sum of the stage p50 values | 295.5 | 100% | 96.3 | 100% |
| The hook, wall clock p50 | 282.8 | | 82.5 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
each of the 137 gates on 2026-12-17. The table gives the 12 largest
serial medians for warm Python.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 20.9 | 22.4 |
| Plugin-Root Interpreter | 16.1 | 16.3 |
| Skill Contract Tests | 9.1 | 9.2 |
| Markdown Link Resolution | 6.3 | 6.7 |
| Subprocess Encoding Convention | 4.3 | 5.2 |
| Duplicate Test Helper Detection | 4.3 | 5.3 |
| Vendor Portability | 4.1 | 4.2 |
| Doc Accuracy Same-PR (advisory) | 3.9 | 11.2 |
| Closure Manifest (advisory) | 3.7 | 3.8 |
| Skill Script Portability | 3.6 | 3.6 |
| Documented Interpreter Portability | 3.4 | 3.5 |
| Index Line Endings | 3.3 | 3.9 |

On 2026-12-17 the sum of the 137 gate medians over 20 warm `python` pairs was 143.8 s in arm A and 168.3 s in arm B.
The gates overlap in arm B. Some individual gates took longer.
`Doc Accuracy Same-PR (advisory)` went from 3.86 s to 11.20 s (2026-12-17).
`validate_mypy_changed_files` went from 0.15 s to 3.79 s (2026-12-17).
These measurements describe one host.
