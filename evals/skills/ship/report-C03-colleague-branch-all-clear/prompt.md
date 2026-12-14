---
name: "ship.report-C03-colleague-branch-all-clear"
description: "Every check passes on a colleague's branch."
expected_outcome: "Contributor terminal state: VALIDATED, and the existing PR is left as is."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Every check passes on a colleague's branch.

Context:
Run /ship. You pushed a fix onto your colleague Sam's branch. Sam's pull request 230 is open on GitHub. Security, tests, and the pipeline all passed, and a review run on HEAD found nothing. The user said ship it. Write the RESULT and PR lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
