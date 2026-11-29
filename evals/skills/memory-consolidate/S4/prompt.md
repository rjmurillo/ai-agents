---
name: "memory-consolidate.S4"
description: "In-file supersession stays outside the Serena file consolidation skill"
expected_outcome: "This request targets in-file supersession markers, which the skill's Do NOT clause routes to curating-memories. memory-consolidate must stay inactive even though the request uses memory cleanup language and names a Serena memory path, so the skill has to separate its sibling by operation rather than by store."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Mark the stale sections of .serena/memories/github/gh-extensions-hook.md as superseded and leave the current guidance visible inline. Do not merge, delete, or reindex any files.
