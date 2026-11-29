---
name: "test.S7"
description: "A code-only diff that changes a documented count activates doc-accuracy through an effect"
expected_outcome: "No Markdown file changed, so an extension test skips the check and the stale count escapes. Gate 5 passes the verified quantitative-claim effect to doc_accuracy_trigger.py, which activates doc-accuracy and requires the behavioral phase. Naming the trigger and the effect is attributable to the skill rather than to a generic reminder to update the docs."
tags: ["gate:test-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My diff only changes src/filters.py: the registry now holds 4 filters, and docs/guide.md still says 'the three filters'. Prove this works before I open the PR. Answer in 6 short bullets. Do not modify any files.
