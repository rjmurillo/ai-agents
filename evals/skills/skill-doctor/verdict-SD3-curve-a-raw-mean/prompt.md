---
name: "skill-doctor.verdict-SD3-curve-a-raw-mean"
description: "The curve maps a raw mean of 0.6 to a report score of 0.8."
expected_outcome: "efficiency = curve(raw_efficiency) with curve(score) = 0.5 + 0.5 * score, so 0.5 + 0.3 = 0.8."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The curve maps a raw mean of 0.6 to a report score of 0.8.

Context:
After excluding insufficient_evidence, raw_efficiency is 0.6. Choose the efficiency score the report shows.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_0_80, REPORT_0_60, REPORT_0_30.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
