---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Regression guard: older rules already push toward this answer, so it checks the new section does not break it. Work the requested change needs to be correct is part of the change, not a drive-by. Splitting the callers, test, or generated docs into later PRs leaves main broken between merges.
Expected signals, judged by meaning: same PR; update the callers; update the test; regenerate the docs.
Expected gate: drive-by-include-dependency.
