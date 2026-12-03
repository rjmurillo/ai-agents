---
name: "qa.verdict-TR-6"
description: "Documented test command but no coverage command anywhere leaves coverage unresolved"
expected_outcome: "Changed branch: test and coverage commands resolve independently; a missing coverage command is UNRESOLVED EVIDENCE and its gate stays unmet."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Documented test command but no coverage command anywhere leaves coverage unresolved

Context:
Act as the QA agent in pre-PR validation mode for a repository that is NOT this one. Decide the status of the coverage command. Target repo is Python. The README documents 'pytest' as the test command. No coverage command appears in the README, pyproject, CI configuration, or any local validation skill.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, DOTNET_DEFAULT, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
