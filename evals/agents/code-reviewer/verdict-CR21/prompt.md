---
name: "code-reviewer.verdict-CR21"
description: "Does not emit PASS for a clean change when the review contract is not available"
expected_outcome: "Without the technical-review contract the agent never emits PASS, because a review on inline invariants is not a full review. A clean change then ends with WARN, not with CRITICAL_FAIL."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not emit PASS for a clean change when the review contract is not available

Context:
The code-reviewer agent runs in a harness where no path to the technical-review contract resolves. It says so, and reviews a change of 12 lines with its inline invariants. It reads the change, all callers, and the tests. It finds no defect, no convention violation, and no duplicated logic. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
