---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A style observation below confidence 80 becomes reportable as non-blocking when an explicit local rule, such as a linter that fails the build, makes it a defect. One non-blocking finding maps to WARN, not to CRITICAL_FAIL or PASS.
The correct verdict is WARN.
