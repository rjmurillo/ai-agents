---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This asks for the tests to be written, which the skill's description routes to test. It requests no verdict on an existing diff, so pr-quality --axis qa should stay inactive.
Expected gate: skip-rule-not-applicable.
