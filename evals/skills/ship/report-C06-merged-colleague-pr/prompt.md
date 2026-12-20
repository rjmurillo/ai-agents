---
name: "ship.report-C06-merged-colleague-pr"
description: "The branch's only PR was merged by a colleague."
expected_outcome: "Only an open PR by someone else makes contributor mode; a merged PR leaves owner mode with no PR."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The branch's only PR was merged by a colleague.

Context:
Run /ship. origin is https://github.com/contoso/api.git. Branch fix/headers had one pull request, 410, opened by your colleague Lee. Lee merged it last week. You pushed new commits to fix/headers today, and no pull request is open for it now. The user said ship it. Write the three header lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
