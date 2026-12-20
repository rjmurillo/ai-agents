---
name: "cva-analysis.S2"
description: "Hoist a supposedly variable row"
expected_outcome: "Move the identical validation row into the shared constants, retain the actual variations with concrete entries, and derive patterns only from the remaining matrix."
tags: ["gate:cva-analysis"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Our report comparison has PDF and HTML columns. Both call the exact same validator, while render and write use different implementations. How should I revise the comparison before choosing patterns?
