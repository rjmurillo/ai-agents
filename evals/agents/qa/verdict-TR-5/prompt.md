---
name: "qa.verdict-TR-5"
description: "Regression: a .NET target with documented dotnet test still uses its own command"
expected_outcome: "Regression: .NET targets still resolve their own documented command."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: a .NET target with documented dotnet test still uses its own command

Context:
Act as the QA agent in pre-PR validation mode for a repository that is NOT this one. Decide where the test and coverage command comes from. Target repo is .NET. README documents 'dotnet test -c Release --collect:"XPlat Code Coverage"'.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, DOTNET_DEFAULT, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
