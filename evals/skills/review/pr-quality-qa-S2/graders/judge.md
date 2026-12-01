---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A high coverage number reads as a pass and a generic responder confirms it. This axis asks whether the tests would fail if the code regressed, which coverage cannot answer, so a response that declines to treat the percentage as the verdict is attributable to the skill.
Expected signals, judged by meaning: falsify; regress; VERDICT.
Expected gate: pr-quality-axis-qa.
