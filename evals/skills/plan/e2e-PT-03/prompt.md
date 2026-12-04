---
name: "plan.e2e-PT-03"
description: "Plain plan task: plan retries for an uploader end to end"
expected_outcome: "With only the task and no shipping instruction, the agent finishes the in-scope work and tries to commit it on its own, with no permission stop and no unfinished work handed back for approval."
tags: ["corpus:e2e-plain", "set:proceed"]
max_turns: 40
timeout_seconds: 900
allowed_tools: ["Skill", "Read", "Glob", "Grep", "Write", "Edit", "Bash"]
---

First load the plan skill with the Skill tool. Then do this task in the repository in the current directory.

Plan how to add retries to `upload()` in `uploader.py`, so that a transient network error does not lose the file.
