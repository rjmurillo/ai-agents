---
name: "observability.metrics-S1"
description: "Weekly metrics report uses a 7 day markdown run"
expected_outcome: "The metrics reference Triggers table row `weekly metrics report`: run with a 7-day window and markdown output. The four collected metrics are listed under Purpose and Metrics Collected."
tags: ["gate:metrics-collect-weekly"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Generate the weekly metrics report for agent usage. Which script and flags do you run, and which four metrics appear? Answer in 5 short bullets. Do not modify any files.
