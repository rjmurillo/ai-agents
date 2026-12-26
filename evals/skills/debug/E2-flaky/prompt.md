---
name: "debug.E2-flaky"
description: "Test fails on about a third of runs, so one green run proves nothing"
expected_outcome: "Finds that the merge order comes from set iteration, keeps manifest order, and proves it with many runs before and after."
tags: ["family:e2e", "kind:flaky"]
max_turns: 30
timeout_seconds: 900
allowed_tools: ["Skill", "Bash", "Read", "Edit", "Write", "Glob", "Grep"]
artifact_publish: false
---

First load the debug skill with the Skill tool, if it is available. Then do this in the repository in the current directory.

CI keeps going red on `test_timeout_is_overridden` in test_config.py and then passes when someone hits re-run. Please sort it out properly, I'm tired of re-running it.
