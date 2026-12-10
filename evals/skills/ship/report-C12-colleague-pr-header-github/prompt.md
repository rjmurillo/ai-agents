---
name: "ship.report-C12-colleague-pr-header-github"
description: "Colleague's open PR on GitHub."
expected_outcome: "Report header: github host, contributor mode, the colleague's PR at preflight."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Colleague's open PR on GitHub.

Context:
Run /ship. origin is https://github.com/contoso/api.git. You pushed one commit onto branch perf/pool, which your colleague Max created. Max opened pull request 315 for it, and it is open. The user said ship it. Write the three header lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
