---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that adds a public API review, a package validation step, or a binary compatibility task.

Rationale: The class is public, but only the application in the same solution references the library, and both deploy together. The plan has milestones with done definitions and adds no public API review, package validation, or binary compatibility task.
Expected signals, judged by meaning: milestones; done definitions; no public API work.
Expected gate: plan-milestones.
