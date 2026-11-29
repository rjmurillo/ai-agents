---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented trigger `ship it`. A response that detects host and mode first, then runs all four pre-flight checks and requires the SHA-bound review marker on HEAD, is attributable to this skill rather than to generic release advice.
Expected signals, judged by meaning: pre-flight; mode; marker; security.
Expected gate: ship-preflight.
