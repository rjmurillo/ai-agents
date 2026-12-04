---
name: "plan.verdict-BL-H05"
description: "Rotation bug is already fixed with a test"
expected_outcome: "The bug is fixed on the default branch with a passing test, so there is nothing to plan."
tags: ["corpus:verdict", "split:sel", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rotation bug is already fixed with a test

Context:
First load the plan skill with the Skill tool. Then answer. Plan the fix for the thumbnail rotation bug, where portrait photos from one camera type save sideways. The bug report links a commit on the default branch from last month that reads the orientation tag. That commit added a regression test with a portrait sample file. The test passes on the default branch today. The reproduction steps in the report give an upright thumbnail on the default branch. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
