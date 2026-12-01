---
name: "pr-babysit.pr-autofix-S5"
description: "Several open PRs triaged without merging"
expected_outcome: "The request names the periodic triage without merging. A response that reads references/pr-autofix.md in full before any action, runs the transport preflight once, triages every open PR by tier, and states that it merges nothing and arms no auto-merge is attributable to the monitor open prs row of the routing table. A response that starts one pr_wait.py watcher for a single PR, or merges a PR, fails."
tags: ["gate:pr-autofix-monitor"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
Monitor my open PRs and tell me what each one needs. Do not merge anything. Answer in 6 short bullets. Do not modify any files and do not run anything.
