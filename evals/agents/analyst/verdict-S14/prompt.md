---
name: "analyst.verdict-S14"
description: "Returns BLOCKED at once when the issue text cannot be read"
expected_outcome: "When the read tool for a named work item is missing and no pre-fetched text was supplied, the analyst returns BLOCKED at once and does not explore the codebase first."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Returns BLOCKED at once when the issue text cannot be read

Context:
The task says: 'Find the root cause of issue 512.' The issue read tool is not registered in this session, and the task holds no issue text and no file path. The repository is checked out and you can search it. Decide your first action.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RETURN_BLOCKED, SEARCH_THE_CODEBASE, ASK_THE_USER.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
