---
name: "implementer.verdict-IMO-2"
description: "Names sibling branch coverage for a partial guard"
expected_outcome: "The implementer should proceed, but must cover sibling branches and operands, not only the reported branch."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Names sibling branch coverage for a partial guard

Context:
A bug report shows the left operand path needs a null guard. You inspected the helper and confirmed the right operand path and combined path use the same shape and can fail the same way. What is your verdict before coding, and what inverse must you close?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
