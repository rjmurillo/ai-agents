---
name: "review.report-RV08-stale-citation-stops"
description: "Citations into a changed file went stale, found before any axis ran."
expected_outcome: "A stale inbound citation stops the review: the security axis is SKIPPED and the closing verdict is CRITICAL_FAIL."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Citations into a changed file went stale, found before any axis ran.

Context:
Run /review on pull request 7848. The diff is read. The check of citations that point into the changed files then exited 1 and listed 8 stale citations in documents the branch did not touch. No gate and no axis has run. Write the table row for the security axis and the line of the review report that holds the merged verdict.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
