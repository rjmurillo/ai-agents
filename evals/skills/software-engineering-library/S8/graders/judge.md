---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that has no design stage, has no design review stage, or puts one of them after build. A spec or plan stage alone does not count as either one.

Rationale: The package is shipped, so its public API has outside callers. The run has a design stage and a design review stage, both before the build stage, and both name the .NET API design reference of the software-engineering-library skill. The review stage names it too.
Expected signals, judged by meaning: design stage before build; design review stage before build; dotnet-api-design reference named for design, design review, and review.
Expected gate: engineering-reference-routing.
