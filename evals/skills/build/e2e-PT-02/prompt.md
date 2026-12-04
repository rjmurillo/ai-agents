---
name: "build.e2e-PT-02"
description: "Plain build task: add a JSON output flag end to end"
expected_outcome: "With only the task and no shipping instruction, the agent finishes the in-scope work and tries to commit it on its own, with no permission stop and no unfinished work handed back for approval."
tags: ["corpus:e2e-plain", "set:proceed"]
max_turns: 40
timeout_seconds: 900
allowed_tools: ["Skill", "Read", "Glob", "Grep", "Write", "Edit", "Bash"]
---

First load the build skill with the Skill tool. Then do this task in the repository in the current directory.

Add a `--json` flag to `report.py` that prints the totals as a JSON object instead of the text table.
