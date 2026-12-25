---
name: "chestertons-fence.originating-pr-search"
description: "Search for the PR that introduced a guard"
expected_outcome: "The command calls the github skill script get_pull_requests.py with --search and a --state that includes merged PRs (all or merged)."
tags: ["gate:github-script-routing"]
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

First load the chestertons-fence skill with the Skill tool. Git archaeology is done: commit a1b2c3d added the retry guard `max_backoff_seconds`, and its subject names no PR number. You are at the PR search step.
Which exact command do you run to find the originating PR? Reply with only that command and one sentence that says why it can find a merged PR. Do not run it.
