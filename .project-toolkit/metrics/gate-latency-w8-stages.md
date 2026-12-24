---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The tenth set ran on 2026-12-24 UTC. Arm A used `ebaf4a80d7` and arm B used `ce39d5d9ea`
(both 2026-12-24). See `gate-latency-w8-results.md` for load and limits.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job
p50 values within each arm. Jobs overlap, so the sum can exceed the
hook p50. Both arms ran the same jobs for each class. Over the 20 kept warm
Python pairs of 2026-12-24 UTC the pre-PR job p50 fell from 163.7 s to 36.7 s. The tables group jobs whose p50 was below 0.5 s in both
arms.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 163.7 | 80% | 36.7 | 41% |
| `python-unreachable-statements` | 19.1 | 9% | 19.4 | 22% |
| `worktree-gc-report` | 7.6 | 4% | 9.1 | 10% |
| `path-normalization` | 5.2 | 3% | 5.3 | 6% |
| `security-scan` | 3.9 | 2% | 13.1 | 15% |
| `python-unused-arguments` | 0.8 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.4 | 2% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 13 stages under 0.5 s in both arms | 2.9 | 1% | 3.1 | 3% |
| Sum of stage p50 values | 204.7 | 100% | 89.5 | 100% |
| The hook, wall clock p50 | 188.4 | | 70.7 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 150.6 | 80% | 39.0 | 41% |
| `python-unreachable-statements` | 19.1 | 10% | 19.7 | 21% |
| `worktree-gc-report` | 7.4 | 4% | 9.6 | 10% |
| `path-normalization` | 5.2 | 3% | 5.3 | 6% |
| `python-unused-arguments` | 0.9 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.8 | 0% | 1.5 | 2% |
| `bot-cascade-advisory` | 0.7 | 0% | 1.8 | 2% |
| `security-scan` | 0.6 | 0% | 13.8 | 15% |
| `import-boundaries` | 0.5 | 0% | 0.5 | 0% |
| `push-ref-staleness` | 0.4 | 0% | 0.6 | 1% |
| 9 stages under 0.5 s in both arms | 1.4 | 1% | 1.6 | 2% |
| Sum of stage p50 values | 187.7 | 100% | 94.1 | 100% |
| The hook, wall clock p50 | 171.8 | | 74.2 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 186.6 | 82% | 61.0 | 54% |
| `python-unreachable-statements` | 18.9 | 8% | 19.3 | 17% |
| `worktree-gc-report` | 7.3 | 3% | 8.8 | 8% |
| `path-normalization` | 5.2 | 2% | 5.2 | 5% |
| `security-scan` | 4.3 | 2% | 13.1 | 12% |
| `python-unused-arguments` | 0.8 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.3 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 12 stages under 0.5 s in both arms | 2.7 | 1% | 2.8 | 2% |
| Sum of stage p50 values | 227.1 | 100% | 113.2 | 100% |
| The hook, wall clock p50 | 211.0 | | 94.1 | |

## Gates inside pre-pr-validation

The file `pre-pr-gate-medians-python-warm.json` in `gate-latency-w8/`
records each of the 138 gates over the kept warm Python runs of 2026-12-24 UTC.
The table gives the 12 largest serial medians.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 22.3 | 24.4 |
| Plugin-Root Interpreter | 16.2 | 16.6 |
| Skill Contract Tests | 9.6 | 9.8 |
| Markdown Link Resolution | 8.8 | 9.2 |
| validate_serena_memory_worktree_scope | 5.2 | 6.1 |
| Duplicate Test Helper Detection | 4.9 | 6.1 |
| Subprocess Encoding Convention | 4.6 | 6.1 |
| Doc Accuracy Same-PR (advisory) | 4.5 | 17.1 |
| Vendor Portability | 4.3 | 4.5 |
| Documented Interpreter Portability | 4.3 | 4.6 |
| Closure Manifest (advisory) | 3.9 | 4.0 |
| Skill Script Portability | 3.8 | 3.9 |

Over the 20 kept warm Python pairs of 2026-12-24 UTC the 138 gate
medians summed to 161.1 s in arm A and 213.0 s in arm B. Gates overlap in arm B.
Some gates took longer. The median for `Doc Accuracy Same-PR (advisory)`
rose from 4.46 s to 17.14 s, `Legacy .agents Write Targets` rose
from 2.89 s to 14.46 s and `validate_mypy_changed_files` rose
from 0.17 s to 5.56 s. These measurements describe one host.
