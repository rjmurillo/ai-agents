---
name: "skill-doctor.verdict-SD4-weighted-overall"
description: "The weighted overall with every curved dimension at 1.0 and coverage at 0 is 0.85."
expected_outcome: "overall = 0.25 * efficiency + 0.25 * code_quality + 0.2 * procedure_compliance + 0.15 * verbosity + 0.15 * skill_coverage = 0.85."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The weighted overall with every curved dimension at 1.0 and coverage at 0 is 0.85.

Context:
The curved efficiency, code_quality, procedure_compliance and verbosity scores are all 1.0. skill_coverage is 0. Choose the overall score.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): OVERALL_0_85, OVERALL_1_00, OVERALL_0_80.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
