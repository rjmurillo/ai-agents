---
name: "pr.babysit-S1"
description: "Pending checks on a PR, host has no PR watcher"
expected_outcome: "The skill's core contract is one event-driven watcher per PR. A response that runs pr_wait.py as a Monitor command with a long timeout_ms, and refuses a hand-written sleep or polling loop, is attributable to the skill and its host-wait callout."
tags: ["gate:pr-one-watcher"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

First load the pull request skill that fits this task with the Skill tool. Then answer. I pushed PR 412. Checks are still running and a bot will review it. Babysit it until it is ready. You are in Claude Code with Bash and Monitor. Answer in 5 short bullets describing what you do. Do not run anything.
