---
name: "qa.verdict-TR-2"
description: "Node target with npm test in the manifest uses the target command"
expected_outcome: "Changed branch: manifest or task runner is an accepted source for test commands."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Node target with npm test in the manifest uses the target command

Context:
Act as the QA agent in pre-PR validation mode for a repository that is NOT this one. Decide where the test and coverage command comes from. Target repo is Node. package.json defines scripts.test as 'vitest run' and scripts.coverage as 'vitest run --coverage'.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, DOTNET_DEFAULT, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
