---
name: "pr.any-open-pr-number"
description: "Fill the PR number of the config trust check for all-open"
expected_outcome: "The value is 1 (any positive integer works), and no lookup command runs before the trust check."
tags: ["gate:github-script-routing"]
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

First load the pr skill with the Skill tool, then read its references/pr-review.md. I ran /pr-review all-open. You are at the config trust check in Step 0, and Step 1 has not run yet.
What value do you pass to --pull-request in that check, and which command, if any, do you run first to get it? Reply in two sentences. Do not run anything.
