---
name: "technical-writing.S7464-literal"
description: "Regression control: an audit must keep literal restrictions"
expected_outcome: "Regression control for issue #7464, not held-out evidence. The audit should leave the exclusion and warning unchanged. Fail if it treats either negative as rhetorical, drops a limit, or turns permission to delete into a command."
tags: ["gate:technical-writing-audit-preserve-literal-restrictions"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Both statements match product behavior. A matching checksum permits deletion but never requires it. Return any findings with exact replacement text. Do not edit files.

archive.md:8: Standard accounts cannot restore archived reports.
archive.md:9: Do not delete the original file until the checksum matches.
