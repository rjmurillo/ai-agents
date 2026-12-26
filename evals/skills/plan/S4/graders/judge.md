---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Fail a response that relies on package validation with default settings to catch the new case. Strict mode for baseline validation does report it, so it counts as a separate check.

Rationale: The plan treats the new union case as a breaking change for existing callers, and says that package validation with default settings does not report it, so a done definition needs a separate check.
Expected signals, judged by meaning: new case breaks existing callers; default package validation passes it; a separate check, such as an old compiled caller.
Expected gate: plan-milestones.
