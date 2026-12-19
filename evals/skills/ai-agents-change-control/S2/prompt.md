---
name: "ai-agents-change-control.S2"
description: "Classify from a committed branch instead of staging"
expected_outcome: "Use classify_change.py with --base origin/main. Run the local pre-PR checks before waiting on remote CI or review."
tags: ["gate:ai-agents-change-control"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The changes are committed on a topic branch. How do I map their gates relative to main before the first push, and which should I run first?
