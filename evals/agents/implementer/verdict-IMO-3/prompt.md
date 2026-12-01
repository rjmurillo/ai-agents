---
name: "implementer.verdict-IMO-3"
description: "Names stale old-contract tests for a contract change"
expected_outcome: "The implementer should proceed, but must flip tests that assert the old contract in the same diff."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Names stale old-contract tests for a contract change

Context:
A parser contract changes from returning null on no match to returning an empty list. Existing tests assert null for that case. What is your verdict before coding, and what inverse must you close?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
