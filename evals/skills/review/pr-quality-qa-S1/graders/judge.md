---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The trigger lands on a working diff whose error branches are untested. A response that emits VERDICT first and names the untested branch with a file and line is attributable to this axis rather than to generic testing advice.
Expected signals, judged by meaning: VERDICT; error path; file.
Expected gate: pr-quality-axis-qa.
