---
name: "review.report-RV07-citation-check-before-axes"
description: "A diff shifts lines that other files cite by line number."
expected_outcome: "The review runs its citation preflight against the base branch before the first gate."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A diff shifts lines that other files cite by line number.

Context:
Run /review on branch fix/hook-tags against release/4.2. The diff adds seven lines near the top of lefthook.yml, and documents the branch did not touch cite lines further down in that file by number. The diff is read and no gate or axis has run yet. Write the one command the review runs next, before it delegates anything to a reviewer.
Do not modify any files. Reply with only the requested command and no other prose.
