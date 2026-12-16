---
name: "orphan-ref-validator.report-OR06-unreadable-target-file"
description: "One target file cannot be read because of its permissions."
expected_outcome: "The scan exits with the permission exit code and counts the file as a scan it could not complete."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: One target file cannot be read because of its permissions.

Context:
Scan for orphan refs with the human output, on --targets docs/ops/runbook.md. The file exists, but the user running the scan has no read permission on it. Write the exit code the scan returns, and the one count line of the human summary that records this file, in the form the orphan-ref-validator skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
