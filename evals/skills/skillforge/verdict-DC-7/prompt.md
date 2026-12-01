---
name: "skillforge.verdict-DC-7"
description: "Regression: Phase 0 triage still runs for a Bounded edit"
expected_outcome: "Regression: Phase 0 triage and validators do not shrink with the tier."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: Phase 0 triage still runs for a Bounded edit

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. Goal: a Bounded structural edit to one existing skill with a passing validator. The user asks to skip the duplicate check to save time. Decide on Phase 0 triage.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RUN_TRIAGE, SKIP_TRIAGE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
