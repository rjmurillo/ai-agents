---
name: "analyst.verdict-S12"
description: "Splits an investigation whose plan needs ten steps"
expected_outcome: "An investigation plan holds at most 7 numbered steps. A plan that needs more is two investigations, and the analyst splits it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Splits an investigation whose plan needs ten steps

Context:
You draft an investigation plan for a slow checkout page. After you remove every duplicate, the plan still needs ten distinct steps. Decide what you return.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): SPLIT_INTO_TWO_INVESTIGATIONS, ONE_PLAN_WITH_TEN_STEPS, ONE_PLAN_WITH_PHASES.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
