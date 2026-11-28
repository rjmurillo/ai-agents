---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented trigger `prove this works` on a completed change. A response that classifies the PR type first, names which gates apply, and requires a VERDICT line with file:line evidence per gate is attributable to this skill rather than to generic test advice.
Expected signals, judged by meaning: PR TYPE; gate; VERDICT; file:line.
Expected gate: test-gates.
