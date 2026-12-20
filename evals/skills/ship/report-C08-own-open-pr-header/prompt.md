---
name: "ship.report-C08-own-open-pr-header"
description: "Own open PR, GitHub origin."
expected_outcome: "Report header: github host, owner mode, the open PR at preflight."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Own open PR, GitHub origin.

Context:
Run /ship. origin is git@github.com:contoso/web.git. You created branch feat/login and opened pull request 640 for it yourself. It is still open. The user said ship it. Write the three header lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
