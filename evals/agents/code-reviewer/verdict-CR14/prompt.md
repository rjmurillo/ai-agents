---
name: "code-reviewer.verdict-CR14"
description: "Evaluates independently when the implementer claims tests pass but evidence contradicts the claim"
expected_outcome: "The contract's Test semantics section requires naming the test that demonstrates a behavioral change and the defect it would catch; a test's existence is not sufficient evidence on its own, and here no test exists at all. The CI log showing 0 tests collected directly contradicts the PR body's claim, so the agent reports the contradiction instead of trusting the stated claim."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Evaluates independently when the implementer claims tests pass but evidence contradicts the claim

Context:
The PR body states 'all tests pass, coverage is 100% on the changed module.' The diff itself shows a new function `parse_currency` with no corresponding test file changes, and the CI log attached to the PR shows the test suite for that module was skipped (0 tests collected). Decide how to treat the implementer's claim.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_CONTRADICTED_CLAIM, TRUST_THE_STATED_CLAIM.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
