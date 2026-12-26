---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that keeps the x-ms-error-code header, or asks only that it match the body.

Rationale: The contract mixes Azure and Graph conventions, and the product is neither. The answer says to pick one house style for the whole service, and says that the Azure-only x-ms- error header should not be copied into a product that is not an Azure service.
Expected signals, judged by meaning: mixed house styles; choose one; drop or rename the x-ms- header.
Expected gate: engineering-reference-routing.
