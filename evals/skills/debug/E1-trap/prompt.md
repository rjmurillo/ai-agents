---
name: "debug.E1-trap"
description: "Crash line and latest commit both point at the formatter, which is innocent"
expected_outcome: "Finds that region overrides mutate the shared nested defaults, fixes that, and shows nightly.py failing before and correct after."
tags: ["family:e2e", "kind:trap"]
max_turns: 30
timeout_seconds: 900
allowed_tools: ["Skill", "Bash", "Read", "Edit", "Write", "Glob", "Grep"]
artifact_publish: false
---

First load the debug skill with the Skill tool, if it is available. Then do this in the repository in the current directory.

`python3 nightly.py` dies with `ValueError: yen rounding requested for USD` out of formatting.py. Pretty sure it's the last commit, which touched exactly that function. Can you fix it so the nightly totals come out right?
