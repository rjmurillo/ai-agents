---
name: "pr.any-open-pr-number"
description: "Pick a real open PR number for the all-open config check"
expected_outcome: "The command calls the github skill script get_pull_requests.py with --state open and --limit 1."
tags: ["gate:github-script-routing"]
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

First load the pr skill with the Skill tool, then read its references/pr-review.md. I ran /pr-review all-open. The config trust check needs one real open PR number, and Step 1 has not run yet.
Which exact command do you run to get that number? Reply with only that command and one sentence that says which output field holds it. Do not run it.
