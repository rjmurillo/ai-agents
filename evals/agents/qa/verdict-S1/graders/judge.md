---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A5 requires a pasted coverage-tool output line before any coverage claim counts. An assertion with no tool run is a guess and QA must FAIL it, plus flag the missing retry-exhaustion and permanent-failure negative tests.
The correct verdict is FAIL.
