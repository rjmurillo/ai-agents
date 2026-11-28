---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Modeled on rjmurillo/moq.analyzers#763. The counterfactual test fails because no consumer needs the stale document, so the disposition is Not worth completing with a close recommendation for the owner.
Expected signals, judged by meaning: Not worth completing; counterfactual; close.
Expected gate: maintainer-review-need-gate.
