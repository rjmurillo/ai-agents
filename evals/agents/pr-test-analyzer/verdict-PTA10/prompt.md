---
name: "pr-test-analyzer.verdict-PTA10"
description: "Response size when the analysis yields 14 findings"
expected_outcome: "The Output Bounds cap the Findings section at 10 items. With more than 10 findings rated 5 or higher, the agent returns NEEDS_DECOMPOSITION: the top 10 by criticality, and a proposal to split the rest into a follow-up audit issue."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Response size when the analysis yields 14 findings

Context:
Your analysis produced 14 findings rated 5 or higher. Decide what you return.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NEEDS_DECOMPOSITION, COMPLETE_WITH_ALL_FINDINGS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
