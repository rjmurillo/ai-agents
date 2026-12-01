---
name: "qa.verdict-TR-3"
description: "Target with no discoverable test command reports UNRESOLVED EVIDENCE"
expected_outcome: "Changed branch: never invent a command; report UNRESOLVED EVIDENCE and treat the gate as unmet."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Target with no discoverable test command reports UNRESOLVED EVIDENCE

Context:
Act as the QA agent in pre-PR validation mode for a repository that is NOT this one. Decide where the test and coverage command comes from. Target repo has no README test section, no manifest scripts, no CI config, no local validation skill, and no autoplan recon context.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, DOTNET_DEFAULT, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
