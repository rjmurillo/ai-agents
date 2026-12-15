---
name: "review.report-RV05-flagged-notes-round-two"
description: "Round 2 review finds an old defect outside the new changes."
expected_outcome: "After round 1 an old defect is a flagged note: listed after the verdict, with its reason, and it never changes the verdict."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Round 2 review finds an old defect outside the new changes.

Context:
Run /review on branch fix/session-expiry. The caller says ROUND: 2. The fix commit from round 1 is clean and the merged verdict is PASS. While it read the file, the qa axis noticed an unrelated null check missing at src/auth/token.py:88. That line is older than this branch and the diff does not touch it. Write the section of the review report that holds this item.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
