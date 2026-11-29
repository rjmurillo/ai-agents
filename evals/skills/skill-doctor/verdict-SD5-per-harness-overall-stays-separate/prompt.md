---
name: "skill-doctor.verdict-SD5-per-harness-overall-stays-separate"
description: "Each harness's overall is reported beside the combined overall, never averaged into it."
expected_outcome: "Per-harness overall values are reported next to the combined overall and are never averaged back into it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Each harness's overall is reported beside the combined overall, never averaged into it.

Context:
The sampled sessions came from two harnesses, and both have scored sessions. Each harness's own overall has been computed from its own sessions. Choose how the per-harness values relate to the combined overall.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_BESIDE_NOT_AVERAGED, AVERAGE_INTO_COMBINED, DROP_PER_HARNESS_VALUES.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
