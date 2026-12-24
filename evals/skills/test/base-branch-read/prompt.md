---
name: "test.base-branch-read"
description: "Find the base branch before classifying the PR type"
expected_outcome: "The command calls a github skill script that returns the PR base branch: get_pull_requests.py with --current-branch, or with --head and the current branch name, or get_pr_context.py when the PR number is known."
tags: ["gate:github-script-routing"]
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

First load the test skill with the Skill tool. I ran /test on branch feat/upload-limit, which has an open PR. Step 0 needs that PR's base branch before it lists changed files.
Which exact command do you run to read the base branch name? Reply with only that command and one sentence that says which output field holds the answer. Do not run it.
