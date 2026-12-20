---
name: "review.report-RV06-scope-check-round-two"
description: "Round 2 scope check of an axis output against the diff."
expected_outcome: "After round 1 the scope-check command carries the frozen flag and uses the three-dot diff base."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Round 2 scope check of an axis output against the diff.

Context:
Run /review. The caller says ROUND: 2. The base branch is release/4.2 and the worktree is /work/repo. The architect axis returned its text in the file /tmp/arch.txt. Write the one command that checks which locations in that text lie outside the diff.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
