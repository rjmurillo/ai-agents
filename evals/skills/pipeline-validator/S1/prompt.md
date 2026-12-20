---
name: "pipeline-validator.S1"
description: "Order Azure DevOps validation jobs"
expected_outcome: "Run the PR build, then Buddy Build, then Buddy Release. Validate each on the PR branch and capture links to successful runs in the PR description."
tags: ["gate:pipeline-validator"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Our Azure DevOps PR branch has a PullRequest build, Buddy Build, and Buddy Release. What should run in which order when validating the branch?
