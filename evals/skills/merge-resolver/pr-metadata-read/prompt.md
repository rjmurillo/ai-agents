---
name: "merge-resolver.pr-metadata-read"
description: "Fetch PR metadata in Phase 1"
expected_outcome: "The command calls the github skill script get_pr_context.py with --pull-request 482."
tags: ["gate:github-script-routing"]
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

First load the merge-resolver skill with the Skill tool. PR 482 conflicts with main and shell access is confirmed. You are at step 1.1.
Which exact command do you run to fetch the PR metadata? Reply with only that command and one sentence that says what you read from it. Do not run it.
