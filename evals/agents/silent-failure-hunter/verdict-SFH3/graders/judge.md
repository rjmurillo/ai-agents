---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A comment can explain why cleanup failure is non-fatal, but it cannot reveal that a failure occurred. The cleanup exception requires a runtime signal through the repository's established observability path.
The correct verdict is CRITICAL_SILENT_FAILURE.
