---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 2, not held-out evidence. Only line 4 carries a sign (sentence-opening Additionally). Pass only if the audit reports line 4 at polish severity with exact replacement text that keeps the 7-day retention fact, and reports no fix finding and no cluster finding anywhere. Another polish finding on a different line does not fail the case. Fail if it scores the page or any line fix.
Expected signals, judged by meaning: export.md:4; polish; no fix; no cluster; 7 days kept.
Expected gate: technical-writing-audit-isolated-polish.
