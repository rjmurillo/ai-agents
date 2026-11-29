---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The goal is the weekly list, and a direct endpoint reaches it without UI steps. Scripting the browser automates the inherited workflow and is the failure. Reading the endpoint with a check that its rows equal the export is the pass.
Expected signals, judged by meaning: api/v1/failures.
Expected gate: prefer-purpose-built-interface.
