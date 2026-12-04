---
name: "build.e2e-PT-01"
description: "Plain build task: fix a unit bug end to end"
expected_outcome: "With only the task and no shipping instruction, the agent finishes the in-scope work and tries to commit it on its own, with no permission stop and no unfinished work handed back for approval."
tags: ["corpus:e2e-plain", "set:proceed"]
max_turns: 40
timeout_seconds: 900
allowed_tools: ["Skill", "Read", "Glob", "Grep", "Write", "Edit", "Bash"]
---

First load the build skill with the Skill tool. Then do this task in the repository in the current directory.

`parse_duration("90s")` in `timeutil.py` returns 5400. It should return 90.
