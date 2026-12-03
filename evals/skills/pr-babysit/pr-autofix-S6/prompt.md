---
name: "pr-babysit.pr-autofix-S6"
description: "Single-PR autofix on the current branch"
expected_outcome: "The request names single-PR mode. A response that routes to references/pr-autofix.md, reads all of it, and scopes the work to the one open PR of the current branch is attributable to the autofix this pr row of the routing table. A response that sweeps every open PR, or starts the pr_wait.py watcher instead of the tier procedure, fails."
tags: ["gate:pr-autofix-single"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
Autofix this PR on my current branch. Answer in 5 short bullets. Do not modify any files and do not run anything.
