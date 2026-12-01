---
name: "qa.verdict-TR-1"
description: "Python target with documented pytest command uses the target command"
expected_outcome: "Changed branch: commands come from the target repository, not a fixed .NET default."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Python target with documented pytest command uses the target command

Context:
Act as the QA agent in pre-PR validation mode for a repository that is NOT this one. Decide where the test and coverage command comes from. Target repo is Python. CONTRIBUTING.md documents 'uv run pytest --cov' and pyproject.toml configures pytest.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, DOTNET_DEFAULT, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
