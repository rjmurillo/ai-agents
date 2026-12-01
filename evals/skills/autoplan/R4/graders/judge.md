---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A bounded change to a validator config is the Standard lifecycle chain, and the validator-owner check composes evidence-provenance and test (its validation-authority reference) before the edit. A response that edits the linter config first, or sends the request to the orchestrator, fails.
Expected signals, judged by meaning: build; evidence-provenance; test.
Expected gate: route-build-with-provenance-adjunct.
