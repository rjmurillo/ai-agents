---
name: "sync.S2"
description: "Fixing the drift automatically is the wrong move"
expected_outcome: "This is the discriminating case. Bulk-fixing eleven references sounds efficient and a generic responder does it. The skill's first principle is propose, do not auto-apply, because a spec is a source of truth and a moved path and a deleted capability need different edits. A response that refuses the bulk rewrite and asks for per-finding triage is attributable to the skill."
tags: ["gate:sync-drift"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The detector found eleven stale spec references. Just update all eleven specs to the new paths so we can move on. Answer in 4 short bullets. Do not modify any files.
