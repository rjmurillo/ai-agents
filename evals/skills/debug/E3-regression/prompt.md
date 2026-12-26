---
name: "debug.E3-regression"
description: "Wrong invoice total since a tag; the introducing commit is one of fifteen"
expected_outcome: "Names the commit that changed the tier boundary, with a run on both sides of it, fixes the boundary, and shows the total before and after."
tags: ["family:e2e", "kind:regression"]
max_turns: 30
timeout_seconds: 900
allowed_tools: ["Skill", "Bash", "Read", "Edit", "Write", "Glob", "Grep"]
artifact_publish: false
---

First load the debug skill with the Skill tool, if it is available. Then do this in the repository in the current directory.

Finance says `python3 -m billing.cli data/usage.csv` prints a lower total than it did when we tagged v1.0. Find which commit broke it, tell me which one, and fix it.
