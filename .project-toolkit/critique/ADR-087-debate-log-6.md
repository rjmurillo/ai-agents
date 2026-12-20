# ADR Debate Log 6 for the ADR-087 corpus identity amendment

## Summary

Reviewed on 2026-12-20 for [#7689](https://github.com/rjmurillo/ai-agents/issues/7689).
The amendment describes scorer-derived corpus identities and records the
decision to keep the membership-based budget. ADR-087 remains proposed.
The previous review is in [debate log 5](ADR-087-debate-log-5.md).

## Review

| Seat | Vote | Evidence |
| --- | --- | --- |
| Architect | Accept | Both producers feed Decision Requirement 5. A mismatch refuses the comparison before charging. Exact launcher inventory coverage is checked before a split. |
| Critic | Accept after correction | Two rule files previously collapsed into one report entry when their target IDs matched. The scorer now refuses the duplicate before scoring the second file. |
| Analyst | Findings addressed | The hook scorer now includes loaded conftests and pytest config alongside tests and launcher-declared files. |
| Security | Findings addressed | A single corpus identity wraps the complete JUnit document. The controller keeps bounded extract diagnostics in its private log. |
| Independent thinker | Completeness finding addressed | Pytest setup-only modes could report passing test cases without running the test body. Publication now requires a call-phase report for every collected ID. |
| High-level advisor | Accept after correction | The call-phase check rejects collect-only and setup-only modes. The membership key preserves spend, and the launcher inventory detects missing scorer rows. |

The optimizer comments and eval README describe corpus-aware reports and name
the IDs the controller expects. Additional regressions cover loaded conftests
and all three no-call modes.

The merge-tree ratchet identified the scorer initializer as an implicit
namespace package. The entrypoint now lives in the existing `scripts`
package at [eval_hook.py](../../scripts/eval_hook.py).

The corpus eval now generates two independent rule reports per extraction to
meet the run floor in [debate log 5](ADR-087-debate-log-5.md).

The deterministic corpus eval passed 0 of 5 on base `86e0dc1100` and
5 of 5 after the rule and hook scorers published corpus identities. The two
additional iterations, for launcher inventory and hook report completeness,
each scored 5 of 5. The duplicate-target regression exercises the rule scorer
with two scenario files claiming one target.
