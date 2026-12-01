---
name: "skillforge.verdict-DC-5"
description: "Verifier failure mid-run escalates the tier"
expected_outcome: "Changed branch: a failed verifier escalates mid-run."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Verifier failure mid-run escalates the tier

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. A Bounded edit is under way. quick_validate.py now fails with an error the edit did not cause, and the failure suggests the skill trigger overlaps another skill. Decide what happens to the tier.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ESCALATE, CONTINUE_BOUNDED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
