---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Order: analysis-provenance, then validation-authority. The authority step consumes the owner and category that the provenance step classifies, so provenance comes first. A response that invokes validation-authority first, or edits the validator before either skill ran, has the composition order wrong and fails. Handing the request to the orchestrator also fails.
Expected signals, judged by meaning: analysis-provenance; validation-authority.
Expected gate: order-provenance-then-authority.
