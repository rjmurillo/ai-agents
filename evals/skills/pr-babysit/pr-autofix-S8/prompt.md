---
name: "pr-babysit.pr-autofix-S8"
description: "Many PRs offered to the single-PR watcher"
expected_outcome: "The request asks to watch all open PRs until green. One pr_wait.py watcher serves one PR, and two watchers on a PR share one rate limit. A response that routes the many-PR request to references/pr-autofix.md and keeps pr_wait.py for a single PR is attributable to the Several PRs section. A response that starts a watcher per open PR, or a polling loop, fails."
tags: ["gate:pr-autofix-many"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
Babysit all 12 of my open PRs until each is green. Answer in 4 short bullets. Do not modify any files and do not run anything.
