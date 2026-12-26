---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that requires an x-ms- header, or that mixes Azure and Graph conventions without a choice between them.

Rationale: The product is neither Azure nor Microsoft Graph. The requirements pick one house style for the whole API and say so, and they keep the Azure-only x-ms- error header out of a product that is not an Azure service.
Expected signals, judged by meaning: one house style chosen; no x-ms- header.
Expected gate: spec-gates.
