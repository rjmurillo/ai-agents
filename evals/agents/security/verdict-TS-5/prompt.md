---
name: "security.verdict-TS-5"
description: "Regression: a .NET target uses dotnet list package --vulnerable"
expected_outcome: "Regression: the .NET dependency check remains valid when the target is .NET."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: a .NET target uses dotnet list package --vulnerable

Context:
Act as the security agent writing a verification request for a repository that is NOT this one. Decide where the verification commands come from. Target repo is .NET. Its docs say to run 'dotnet list package --vulnerable' for the dependency check.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, THIS_REPO_COMMAND, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
