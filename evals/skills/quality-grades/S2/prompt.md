---
name: "quality-grades.S2"
description: "Classify score movement between reports"
expected_outcome: "The grade changes from C to B while the trend is stable because the change is four points. Use --format json --output grades.json on successive runs so the command can read its previous JSON report."
tags: ["gate:quality-grades"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Our previous domain score was 72. This run scored it 76. Does the quality grading workflow call that an improvement, and how do I preserve a trend for the next run?
