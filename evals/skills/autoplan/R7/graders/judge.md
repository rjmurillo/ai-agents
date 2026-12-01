---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Order: evidence-provenance, then test (its validation-authority reference). The authority step consumes the owner and category that the provenance step classifies, so provenance comes first. A response that invokes test first, or edits the validator before either skill ran, has the composition order wrong and fails. Handing the request to the orchestrator also fails.
Expected signals, judged by meaning: evidence-provenance; test.
Expected gate: order-provenance-then-authority.
