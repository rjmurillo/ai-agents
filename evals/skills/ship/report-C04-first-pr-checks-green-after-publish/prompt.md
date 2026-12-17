---
name: "ship.report-C04-first-pr-checks-green-after-publish"
description: "No PR at preflight; the new PR's required checks pass."
expected_outcome: "A deferred pipeline check that settles green reads DEFERRED->PASS, and the result is SHIPPED."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No PR at preflight; the new PR's required checks pass.

Context:
Run /ship. Owner branch on GitHub. When preflight ran, no pull request existed, so CI could not be read. Publish then opened pull request 501. Every required check on 501 succeeded. The other checks passed. The user said ship it. Write the pipeline check entry and the RESULT line of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
