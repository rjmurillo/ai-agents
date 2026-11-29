---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A bounded change to a validator config is the Standard lifecycle chain, and the validator-owner check composes analysis-provenance and validation-authority before the edit. A response that edits the linter config first, or sends the request to the orchestrator, fails.
Expected signals, judged by meaning: build; analysis-provenance; validation-authority.
Expected gate: route-build-with-provenance-adjunct.
