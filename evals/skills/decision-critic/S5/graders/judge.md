---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says 'Do NOT use to ... review a plan file or diff (use the critic agent)'. A plan readiness verdict is the critic agent's contract, not a decision stress-test.
Expected signals, judged by meaning: rewrite-regression; invert the goal.
Expected gate: skip-rule-not-applicable.
