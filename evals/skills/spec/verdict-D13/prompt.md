---
name: "spec.verdict-D13"
description: "Step 9 check 9d fails when PriorArtBlock is removed"
expected_outcome: "AC-12 fail condition is absence of PriorArtBlock; Step 9 must emit a blocking finding and cannot approve while 9d fails."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Step 9 check 9d fails when PriorArtBlock is removed

Context:
Run Step 9 critic on a PRD where the ## Prior Art / Constraints section has been manually removed. Checks 9a, 9b, and 9c pass. Determine the Check 9d verdict and whether the critic may return APPROVED.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
