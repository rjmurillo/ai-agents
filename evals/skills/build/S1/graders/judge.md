---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented trigger `implement this slice` in substance and follows a plan. A response that assigns a complexity tier, runs a pre-mortem before code, and writes the failing test before the implementation is attributable to this skill rather than to generic coding help.
Expected signals, judged by meaning: failing test; tier; pre-mortem; atomic.
Expected gate: build-slice.
