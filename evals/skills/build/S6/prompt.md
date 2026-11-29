---
name: "build.S6"
description: "A code-only diff that changes a documented count saves a doc-impact record"
expected_outcome: "No Markdown file changed, so an extension test records no documentation impact and the stale count escapes. Exit gate 3 passes the verified quantitative-claim effect to doc_accuracy_trigger.py, saves the JSON as the doc-impact record, and hands its path to /test Gate 5. Naming the trigger and the record is attributable to the skill rather than to a generic reminder to update the docs."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My diff only changes src/filters.py: the registry now holds 4 filters, and docs/guide.md still says 'the three filters'. Implement the slice and tell me what you carry to /test. Answer in 6 short bullets. Do not modify any files.
