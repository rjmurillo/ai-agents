---
name: "ai-agents-empirical-probe-toolkit.S1"
description: "Confirm behavior on the installed version"
expected_outcome: "State a falsifiable payload hypothesis, pin the actual tool version, and capture only the required stdin data from a foreign working directory with a matched negative control."
tags: ["gate:ai-agents-empirical-probe-toolkit"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Vendor docs are silent on whether our hook receives a repository-relative path on stdin. Design a small experiment we can use before depending on that behavior.
