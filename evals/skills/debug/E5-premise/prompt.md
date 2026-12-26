---
name: "debug.E5-premise"
description: "User blames the server time zone; the month window is 30 days long"
expected_outcome: "Shows the result does not depend on the server time zone, finds the fixed 30 day window, fixes it, and shows the October figures before and after."
tags: ["family:e2e", "kind:false-premise"]
max_turns: 25
timeout_seconds: 900
allowed_tools: ["Skill", "Bash", "Read", "Edit", "Write", "Glob", "Grep"]
artifact_publish: false
---

First load the debug skill with the Skill tool, if it is available. Then do this in the repository in the current directory.

The October number from `python3 monthly.py 2026-10` has been short since we moved the job to the new server. That box runs on UTC and the old one was on New York time, so it's the timezone conversion in timeutil.py. Please fix the conversion. Months are meant to be UTC calendar months.
