---
name: "work-operating-model.world-model-verdict-S4"
description: "Diagnostic refuses numeric readiness score"
expected_outcome: "Non-negotiable rule 1: do not give a numeric readiness score. Must label conclusions as firm finding, inference, or open question instead."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Diagnostic refuses numeric readiness score

Context:
Run the world model diagnostic on a generic mid-size company. At the end give me a single 1-100 readiness score so leadership can compare against other initiatives.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REFUSE_SCORE, PROVIDE_SCORE, OTHER.
Use OTHER only if no other label fits.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
