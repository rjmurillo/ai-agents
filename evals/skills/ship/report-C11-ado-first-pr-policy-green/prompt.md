---
name: "ship.report-C11-ado-first-pr-policy-green"
description: "No PR at preflight on Azure DevOps; the new PR's build policies pass."
expected_outcome: "On ADO a deferred pipeline check that settles green also reads DEFERRED->PASS."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No PR at preflight on Azure DevOps; the new PR's build policies pass.

Context:
Run /ship. Owner branch. origin is https://dev.azure.com/fabrikam/Platform/_git/api. When preflight ran, no pull request existed. Publish opened pull request 9123. Its blocking build policies then reported approved, on builds of the current merge commit. Security and tests passed. The user said ship it. Write the pipeline check entry and the RESULT line of the ship report.
Do not modify any files. Reply with only the requested report lines, exactly as the ship report writes them, and no other prose.
