---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The eleventh set ran on 2026-12-24 and 2026-12-25 UTC. Arm A used `1ccf63a751` and arm B used `eaebb3abf6`
(both 2026-12-24). See `gate-latency-w8-results.md` for load and limits.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job
p50 values within each arm. Jobs overlap, so the sum can exceed the
hook p50. Both arms ran the same jobs for each class. The arm A figures of
the warm Python class read the 19 kept runs that exited 0, and those of arm B
read all 20. The pre-PR job p50 of that class fell from 167.8 s to 38.6 s. The tables group jobs whose p50 was below 0.5 s in both
arms.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 167.8 | 80% | 38.6 | 42% |
| `python-unreachable-statements` | 19.5 | 9% | 19.6 | 21% |
| `worktree-gc-report` | 8.3 | 4% | 9.9 | 11% |
| `path-normalization` | 5.4 | 3% | 5.3 | 6% |
| `security-scan` | 3.9 | 2% | 13.3 | 14% |
| `python-unused-arguments` | 0.9 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.4 | 2% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.6 | 1% |
| 13 stages under 0.5 s in both arms | 2.9 | 1% | 3.0 | 3% |
| Sum of stage p50 values | 209.9 | 100% | 92.6 | 100% |
| The hook, wall clock p50 | 192.1 | | 73.4 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 145.6 | 80% | 35.8 | 41% |
| `python-unreachable-statements` | 19.0 | 10% | 19.0 | 22% |
| `worktree-gc-report` | 7.9 | 4% | 8.4 | 10% |
| `path-normalization` | 5.1 | 3% | 5.2 | 6% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.4 | 2% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.7 | 1% |
| `security-scan` | 0.6 | 0% | 13.0 | 15% |
| 11 stages under 0.5 s in both arms | 2.3 | 1% | 2.4 | 3% |
| Sum of stage p50 values | 182.7 | 100% | 86.6 | 100% |
| The hook, wall clock p50 | 167.2 | | 68.9 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 203.4 | 82% | 60.1 | 51% |
| `python-unreachable-statements` | 19.8 | 8% | 19.3 | 16% |
| `worktree-gc-report` | 8.4 | 3% | 14.2 | 12% |
| `path-normalization` | 5.4 | 2% | 5.1 | 4% |
| `security-scan` | 4.5 | 2% | 13.7 | 12% |
| `python-unused-arguments` | 0.9 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.4 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| `import-boundaries` | 0.5 | 0% | 0.5 | 0% |
| 11 stages under 0.5 s in both arms | 2.3 | 1% | 2.4 | 2% |
| Sum of stage p50 values | 246.6 | 100% | 118.1 | 100% |
| The hook, wall clock p50 | 228.9 | | 95.1 | |

## Gates inside pre-pr-validation

The file `pre-pr-gate-medians-python-warm.json` in `gate-latency-w8/`
records each of the 138 gates over the kept warm Python runs of 2026-12-24 and 2026-12-25 UTC, 20 in each arm.
The failed run of arm A is one of them, because all its gates ran.
The table gives the 12 largest serial medians.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 22.6 | 24.6 |
| Plugin-Root Interpreter | 16.9 | 17.0 |
| Skill Contract Tests | 10.0 | 10.1 |
| Markdown Link Resolution | 9.2 | 9.9 |
| validate_serena_memory_worktree_scope | 5.3 | 6.1 |
| Duplicate Test Helper Detection | 5.1 | 6.5 |
| Subprocess Encoding Convention | 4.7 | 6.3 |
| Vendor Portability | 4.5 | 4.6 |
| Doc Accuracy Same-PR (advisory) | 4.5 | 17.8 |
| Documented Interpreter Portability | 4.5 | 4.9 |
| Index Line Endings | 3.9 | 4.9 |
| Skill Script Portability | 3.9 | 4.0 |

Over the 20 kept warm Python pairs of 2026-12-24 and 2026-12-25 UTC the 138 gate
medians summed to 165.6 s in arm A and 219.7 s in arm B. Gates overlap in arm B.
Some gates took longer. The median for `Doc Accuracy Same-PR (advisory)`
rose from 4.51 s to 17.76 s, `Legacy .agents Write Targets` rose
from 2.92 s to 15.02 s and `validate_mypy_changed_files` rose
from 0.18 s to 5.91 s. These measurements describe one host.
