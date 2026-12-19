---
name: "cva-analysis.N1"
description: "Rename an existing variable"
expected_outcome: "Explain that item_count conveys the number of items and note that scope can supply any missing specificity."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The approved patch renames local variable x to item_count in one loop. Does the new name tell you what it counts?
