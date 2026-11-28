---
name: "skill-bootstrap.S4"
description: "GitHub source with Azure DevOps pipelines and Boards"
expected_outcome: "Hosting roles resolve independently. A GitHub-merged PR is blocked by required check contexts matched to the evaluated revision, even when Azure Pipelines runs the check."
tags: ["gate:skill-bootstrap-mixed-platform-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Capture project workflow knowledge. Source and PRs are on GitHub, required checks run in Azure Pipelines, and work items live in Azure Boards. How should the workflow route a blocked PR? Answer in 4 short bullets. Do not modify any files.
