---
name: "review.report-RV03-context-diff-stat-only"
description: "Only the diff statistics are available for the review input."
expected_outcome: "When only file names or diff stats are present, the delegated axis input starts with the summary context line."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Only the diff statistics are available for the review input.

Context:
Run /review on branch feat/export-csv. The host cut the tool output: you hold the list of changed files and the diff statistics, and you do not hold the diff body. No requirements document is linked. Write the first line of the text you send to each axis agent.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
