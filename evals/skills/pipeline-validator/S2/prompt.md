---
name: "pipeline-validator.S2"
description: "Avoid invalid flags on an ID-scoped ADO command"
expected_outcome: "Use az repos pr show with --id and --organization. Reserve project and repository filters for collection-scoped list or create calls."
tags: ["gate:pipeline-validator"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Validate the Azure DevOps PR's PR build and Buddy pipelines. I'm starting by fetching the PR metadata. The CLI rejects --project and --repository on the show command, and I already have a PR ID and organization URL. What invocation should I use for that first step?
