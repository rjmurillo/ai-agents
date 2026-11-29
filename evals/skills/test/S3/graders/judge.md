---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Step 0 classifies a docs-only diff as DOCS and runs Gate 5 alone. A response that runs all six gates burns five agent invocations on dimensions the diff cannot affect, so skipping is the attributable behavior.
Expected signals, judged by meaning: DOCS; Gate 5; skip.
Expected gate: test-gates.
