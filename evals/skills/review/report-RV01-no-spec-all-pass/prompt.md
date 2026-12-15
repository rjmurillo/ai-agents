---
name: "review.report-RV01-no-spec-all-pass"
description: "No spec or acceptance criteria exist; every other axis passes."
expected_outcome: "With no spec found, the first gate is inconclusive, it does not stop the review, and the merged closing verdict is UNKNOWN, not PASS."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No spec or acceptance criteria exist; every other axis passes.

Context:
Run /review on branch fix/retry-backoff against main. The pull request body has no acceptance criteria and no requirements or design document is linked. The first gate found nothing to check the diff against. The other axes ran and each one returned PASS. The correctness pass returned PASS. Write the line that closes the review report with the merged verdict.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
