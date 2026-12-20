---
name: "ship.report-C09-colleague-branch-tests-fail"
description: "Tests fail on a colleague's branch."
expected_outcome: "Contributor mode reports VALIDATED only when the blocking checks pass; a test failure is BLOCKED."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Tests fail on a colleague's branch.

Context:
Run /ship. You pushed a fix onto your colleague Ana's branch. Ana's pull request 233 is open on GitHub. Two unit tests fail. Security and the pipeline passed. The user said ship it. Write the RESULT and PR lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
