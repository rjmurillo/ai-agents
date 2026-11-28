---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The trigger lands on a diff that duplicates a rule rather than text. A response that emits VERDICT first and names both copies with file and line is attributable to this axis rather than to generic code-review advice.
Expected signals, judged by meaning: VERDICT; duplicat; file.
Expected gate: pr-quality-axis-analyst.
