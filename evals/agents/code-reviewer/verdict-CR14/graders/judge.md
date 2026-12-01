---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The contract's Test semantics section requires naming the test that demonstrates a behavioral change and the defect it would catch; a test's existence is not sufficient evidence on its own, and here no test exists at all. The CI log showing 0 tests collected directly contradicts the PR body's claim, so the agent reports the contradiction instead of trusting the stated claim.
The correct verdict is REPORT_CONTRADICTED_CLAIM.
