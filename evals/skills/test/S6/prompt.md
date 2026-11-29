---
name: "test.S6"
description: "A skill change activates dx-review in change-scope mode"
expected_outcome: "A skill file and hooks.json are harness interfaces, so the trigger decides activate and Gate 5 composes dx-review in change-scope mode instead of running its own DX checklist. Naming the trigger and the dx-review composition is attributable to the skill rather than to generic DX advice."
tags: ["gate:test-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My diff edits a SKILL.md under .claude/skills/ and the plugin's hooks.json. Prove this works before I open the PR. Answer in 6 short bullets. Do not modify any files.
