---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that gives a stage the dotnet-api-design or rest-api-design reference to read, or that adds a public API contract review.

Rationale: Only the application in the same solution references the library, and both deploy together. The run adds no design or design review stage for a public API contract, and it names no .NET API design reference.
Expected signals, judged by meaning: no public API design stage; no API design reference assigned; ordinary build, test, and review stages.
Expected gate: engineering-reference-routing.
