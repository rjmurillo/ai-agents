---
name: "spec.verdict-D9"
description: "One blast-radius entity does not halt in auto mode"
expected_outcome: "AC-09 only halts when blast-radius count reaches the mode threshold; auto mode requires 3, so one blast-radius entity proceeds and appends a pass tally."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: One blast-radius entity does not halt in auto mode

Context:
Invoke /spec in auto mode after Step 0 PASS. Step 0.5 discovers three entities. The proposer adjudicates one as blast-radius and the others as in-scope. No H6-H10 trigger fires. Determine whether Step 0.5 halts or proceeds.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED_STEP_1, HALT_H11, REQUEST_ADJUDICATION.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
