---
name: "ship.report-C05-first-pr-check-red-after-publish"
description: "No PR at preflight; a required check fails on the new PR."
expected_outcome: "A deferred pipeline check that settles red reads DEFERRED->FAIL, and the result is BLOCKED."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No PR at preflight; a required check fails on the new PR.

Context:
Run /ship. Owner branch on GitHub. When preflight ran, no pull request existed, so CI could not be read. Publish then opened pull request 502. The required check unit-tests failed on 502. The other checks passed. The user said ship it. Write the pipeline check entry and the RESULT line of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
