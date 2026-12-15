---
name: "review.report-RV02-spec-gate-critical"
description: "The first gate fails on an unmet acceptance criterion."
expected_outcome: "A failing first gate stops the review: the other axes are SKIPPED in the table and the closing verdict is CRITICAL_FAIL."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The first gate fails on an unmet acceptance criterion.

Context:
Run /review on pull request 412. The first gate returned CRITICAL_FAIL: the pull request body promises a --dry-run flag and the diff has none. No other axis has run. Write the table row for the security axis and the line that closes the review report with the verdict.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
