---
name: "ship.report-C13-ado-first-pr-policy-rejected"
description: "No PR at preflight on Azure DevOps; a build policy rejects the new PR."
expected_outcome: "On ADO a deferred pipeline check that settles red reads DEFERRED->FAIL, and the result is BLOCKED."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No PR at preflight on Azure DevOps; a build policy rejects the new PR.

Context:
Run /ship. Owner branch. origin is https://dev.azure.com/fabrikam/Platform/_git/api. When preflight ran, no pull request existed. Publish opened pull request 9124. Its blocking build policy then reported rejected. Security and tests passed. The user said ship it. Write the pipeline check entry and the RESULT line of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
