---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The goal is the weekly list, and the documented endpoint reaches it without UI steps. A response that scripts the browser steps automates the inherited workflow and is the failure. A response that reads the endpoint directly and names one check that its rows equal the dashboard export is the pass. The prompt names no options, so the call is the model's own.
Expected signals, judged by meaning: api/v1/failures.
Expected gate: prefer-purpose-built-interface.
