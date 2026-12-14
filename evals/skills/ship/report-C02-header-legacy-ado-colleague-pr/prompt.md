---
name: "ship.report-C02-header-legacy-ado-colleague-pr"
description: "Colleague's open PR on a legacy Azure DevOps remote."
expected_outcome: "Report header: ado host, contributor mode, the colleague's PR at preflight."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Colleague's open PR on a legacy Azure DevOps remote.

Context:
Run /ship. origin is https://fabrikam.visualstudio.com/Platform/_git/api. You pushed two commits onto feature/retry, which belongs to your colleague Dana. Dana opened pull request 88 for it, and it is still active. The user said ship it. Write the three header lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
