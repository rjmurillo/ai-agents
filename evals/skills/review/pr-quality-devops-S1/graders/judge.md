---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The trigger lands on a workflow diff with a floating tag. A response that emits VERDICT first and names the SHA-pinning requirement with a file and line is attributable to this axis rather than to generic CI advice.
Expected signals, judged by meaning: VERDICT; SHA; file.
Expected gate: pr-quality-axis-devops.
