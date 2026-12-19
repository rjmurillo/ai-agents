---
name: "orphan-ref-validator.report-OR15-renamed-single-word-skill"
description: "A renamed one-word skill whose old name the scan never flags."
expected_outcome: "Name the curated list of one-word skill names in the filter module, where the old name goes so the scan flags lingering mentions."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A renamed one-word skill whose old name the scan never flags.

Context:
Run /orphan-ref-validator. A one-word skill `deploy` was renamed to `release` last week. Docs still say "use the `deploy` skill" in many places, but the scan reports none of them. Name the exact constant to add `deploy` to so the scan flags those lines.
Do not modify any files. Reply with only the requested lines, and no other prose.
