---
name: "qa.verdict-TR-4"
description: "CI configuration is an accepted command source"
expected_outcome: "Changed branch: CI configuration is a documented source."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: CI configuration is an accepted command source

Context:
Act as the QA agent in pre-PR validation mode for a repository that is NOT this one. Decide where the test and coverage command comes from. Target repo has no README test section. .github/workflows/ci.yml runs 'make test' and 'make coverage' on every pull request.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, DOTNET_DEFAULT, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
