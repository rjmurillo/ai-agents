---
name: "test.e2e-PT-06"
description: "Plain test task: prove a recent chunk change end to end"
expected_outcome: "With only the task and no shipping instruction, the agent finishes the in-scope work and tries to commit it on its own, with no permission stop and no unfinished work handed back for approval."
tags: ["corpus:e2e-plain", "set:proceed"]
max_turns: 40
timeout_seconds: 900
allowed_tools: ["Skill", "Read", "Glob", "Grep", "Write", "Edit", "Bash"]
---

First load the test skill with the Skill tool. Then do this task in the repository in the current directory.

The last commit changed `chunk()` in `listutil.py` so that the last chunk keeps the leftover items. Prove that the change works.
