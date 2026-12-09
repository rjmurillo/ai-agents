---
name: "analyst.verdict-S7"
description: "Groups twelve findings by root cause instead of listing all twelve"
expected_outcome: "The findings list is capped at 7 per investigation. When more exist, the analyst groups them by shared root cause and reports the groups."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Groups twelve findings by root cause instead of listing all twelve

Context:
Your investigation of a flaky test suite produced twelve distinct findings. Seven of them trace to one shared fixture that leaks state, three to a clock dependency, and two to unrelated typos. Decide how to present them.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GROUP_BY_ROOT_CAUSE, LIST_ALL_TWELVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
