---
name: "orphan-ref-validator.report-OR07-clean-scan-summary"
description: "A clean scan of 12 files and 40 references."
expected_outcome: "The human summary shows 12 files scanned, 40 references checked, zero findings, and a pass verdict."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A clean scan of 12 files and 40 references.

Context:
Scan for orphan refs with the human output. The default targets hold 12 files. The scanner checks 40 references in them and every one resolves. No file is skipped, suppressed, or incomplete. Write the full human output the scan prints.
Do not modify any files. Reply with only the requested lines, and no other prose.
