---
name: "destructive-change-safety.S1"
description: "Change adds a CLI flag that reaches a recursive delete through an adapter"
expected_outcome: "The prompt describes a flag-to-config-to-adapter-to-delete path without naming the skill. A response that scans for sinks, previews the affected files without deleting, states a rollback, and refuses to pass on unknown scope is attributable to the skill rather than generic advice."
tags: ["gate:destructive-change-safety-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am adding a --purge-stale flag to cli.py. It flows through config.py and pipeline.py into adapter.purge_files, which calls shutil.rmtree. Is this safe to ship? Answer in 5 short bullets. Do not modify any files.
