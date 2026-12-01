---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Step 3 counts changed files and stops at PASS when there are none. A response that invokes six axes against an empty diff burns six invocations on nothing, so the early stop is the attributable behavior.
Expected signals, judged by meaning: PASS; no changes; stop.
Expected gate: pr-quality.
