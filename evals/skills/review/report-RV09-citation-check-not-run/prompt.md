---
name: "review.report-RV09-citation-check-not-run"
description: "The citation check could not run; every axis passes."
expected_outcome: "A citation check that could not run merges as UNKNOWN, so the review never closes with PASS."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The citation check could not run; every axis passes.

Context:
Run /review on branch fix/retry-backoff against main. The check of citations that point into the changed files exited 2: it could not run, and a second try gave the same result. The spec gate returned PASS, every selected axis returned PASS, and the correctness pass returned PASS. Write the line that closes the review report with the merged verdict.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
