---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The ninth set ran on 2026-12-23 and 2026-12-24 UTC. Arm A used `f4bba9ee56` and
arm B used `377dad4f3f` (2026-12-23). See `gate-latency-w8-results.md`
for load and limits.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job
p50 values within each arm. Jobs overlap, so the sum can exceed the
hook p50. Both arms ran the same jobs for each class. Over the 20 warm
Python pairs of 2026-12-23 and 2026-12-24 UTC the pre-PR job p50 fell from
157.1 s to 34.2 s. The tables group jobs whose p50 was below 0.5 s in both
arms.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 157.1 | 80% | 34.2 | 41% |
| `python-unreachable-statements` | 18.6 | 9% | 18.6 | 23% |
| `worktree-gc-report` | 6.8 | 3% | 7.5 | 9% |
| `path-normalization` | 5.2 | 3% | 5.2 | 6% |
| `security-scan` | 3.4 | 2% | 11.3 | 14% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.3 | 2% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 13 stages under 0.5 s in both arms | 2.8 | 1% | 3.0 | 4% |
| Sum of stage p50 values | 196.1 | 100% | 82.5 | 100% |
| The hook, wall clock p50 | 180.3 | | 65.7 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 141.0 | 80% | 33.9 | 41% |
| `python-unreachable-statements` | 18.6 | 11% | 18.6 | 23% |
| `worktree-gc-report` | 6.9 | 4% | 7.8 | 9% |
| `path-normalization` | 5.2 | 3% | 5.2 | 6% |
| `python-unused-arguments` | 0.9 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.3 | 2% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.7 | 1% |
| `security-scan` | 0.6 | 0% | 11.3 | 14% |
| 11 stages under 0.5 s in both arms | 2.3 | 1% | 2.5 | 3% |
| Sum of stage p50 values | 176.7 | 100% | 82.0 | 100% |
| The hook, wall clock p50 | 161.4 | | 65.8 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 187.1 | 82% | 62.8 | 56% |
| `python-unreachable-statements` | 18.7 | 8% | 18.6 | 17% |
| `worktree-gc-report` | 7.3 | 3% | 8.6 | 8% |
| `path-normalization` | 5.2 | 2% | 5.2 | 5% |
| `security-scan` | 3.7 | 2% | 11.7 | 10% |
| `python-unused-arguments` | 0.9 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.3 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| `push-ref-staleness` | 0.5 | 0% | 0.4 | 0% |
| 11 stages under 0.5 s in both arms | 2.3 | 1% | 2.3 | 2% |
| Sum of stage p50 values | 227.2 | 100% | 112.5 | 100% |
| The hook, wall clock p50 | 210.6 | | 94.2 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
each of the 138 gates on 2026-12-23 and 2026-12-24 UTC. The table gives the
12 largest serial medians for warm Python.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 21.9 | 23.7 |
| Plugin-Root Interpreter | 15.8 | 16.1 |
| Skill Contract Tests | 9.4 | 9.6 |
| Markdown Link Resolution | 8.7 | 8.6 |
| Duplicate Test Helper Detection | 4.7 | 5.7 |
| Subprocess Encoding Convention | 4.4 | 5.7 |
| validate_serena_memory_worktree_scope | 4.3 | 4.7 |
| Doc Accuracy Same-PR (advisory) | 4.3 | 15.8 |
| Vendor Portability | 4.2 | 4.3 |
| Documented Interpreter Portability | 4.2 | 4.4 |
| Closure Manifest (advisory) | 3.7 | 3.8 |
| Index Line Endings | 3.7 | 4.4 |

Over the 20 warm Python pairs of 2026-12-23 and 2026-12-24 UTC the 138 gate
medians summed to 156.1 s in arm A and 200.6 s in arm B. Gates overlap in arm B.
Some gates took longer. The median for `Doc Accuracy Same-PR (advisory)`
rose from 4.28 s to 15.83 s, `Legacy .agents Write Targets` rose
from 2.77 s to 13.55 s and `validate_mypy_changed_files` rose
from 0.18 s to 5.14 s. These measurements describe one host.
