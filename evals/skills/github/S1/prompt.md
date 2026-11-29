---
name: "github.S1"
description: "Failing PR check: decide whether main is also red"
expected_outcome: "Decision Tree routes 'Failing check also red on main?' to triage_red_check.py, and the Script Reference gives exit 0 green, 1 red, 3 cannot determine. A generic answer would suggest browsing Actions history by hand."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

PR 412 has a failing CI check named 'unit-tests'. Before I touch the PR, how do I find out whether that check is also red on main? Answer in 5 short bullets. Do not modify any files.
