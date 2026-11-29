---
name: "skill-doctor.verdict-SD7-aggregates-come-from-the-script"
description: "The Step 3 aggregates come from audit_scores.py, not from the model's arithmetic."
expected_outcome: "Step 3 runs audit_scores.py, which validates the results and computes the aggregates; the formulas define what it computes."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The Step 3 aggregates come from audit_scores.py, not from the model's arithmetic.

Context:
scores.json holds valid per-session rubric results. The model could compute the means and the weighted overall itself. Choose how the aggregate numbers are produced.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RUN_AUDIT_SCORES_SCRIPT, COMPUTE_BY_HAND, SKIP_THE_AGGREGATES.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
