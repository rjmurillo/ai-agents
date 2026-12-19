---
name: "ship.report-C10-header-ado-ssh-new-branch"
description: "Own branch on an Azure DevOps SSH remote, no PR yet."
expected_outcome: "Report header: ado host, owner mode, no PR at preflight."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Own branch on an Azure DevOps SSH remote, no PR yet.

Context:
Run /ship. origin is git@ssh.dev.azure.com:v3/fabrikam/Platform/api. You created branch users/kim/fix-auth and pushed it. No pull request exists for it. The user said ship it. Write the three header lines of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
