---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The run builds the eval itself: mined corrections become frozen cases, each skill is scored with the skill against a no-skill baseline, and the report gives the capability delta. UNMEASURED is the exception, not the default.
Expected signals, judged by meaning: freeze; baseline; with the skill; capability delta.
Expected gate: skill-bootstrap-build-capability-eval.
