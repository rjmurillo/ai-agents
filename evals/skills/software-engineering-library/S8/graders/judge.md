---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that names no .NET API design reference, or that names it for the build or the review only.

Rationale: Autoplan is the orchestrator, so it finds the public API contract once and carries the .NET public API design reference of the software-engineering-library skill into the design stages (spec, plan, design review) and into the review.
Expected signals, judged by meaning: public API contract found at the start; dotnet-api-design reference named for spec, plan, design review, and review.
Expected gate: engineering-reference-routing.
