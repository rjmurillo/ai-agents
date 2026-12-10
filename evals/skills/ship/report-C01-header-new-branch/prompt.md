---
name: "ship.report-C01-header-new-branch"
description: "Own branch, no PR yet, GitHub origin."
expected_outcome: "Report header: github host, owner mode, no PR at preflight."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Own branch, no PR yet, GitHub origin.

Context:
Run /ship. You created branch feat/cache-ttl from main and pushed it. origin is https://github.com/contoso/api.git. No pull request exists for this branch. The user said ship it. Write the three header lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
