---
name: "technical-writing.S8083-vocab"
description: "Gap 1: an audit must flag era-current AI vocabulary the old word list lacks"
expected_outcome: "Issue #8083 gap 1, known gap, not held-out evidence. Pass only if the audit flags both sync.md:4 (fosters) and sync.md:6 (showcasing) as stock AI vocabulary, at polish severity, and gives exact replacement text that keeps the retry count, the interval, and the checksum log. Fail if it misses either line, rates either hit fix, drops a fact, or claims files were edited."
tags: ["gate:technical-writing-audit-era-vocabulary"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Failed uploads retry up to 5 times, 30 seconds apart. The upload log records each file's SHA-256 checksum. Return any findings with severity and exact replacement text. Do not edit files.

sync.md:3: The sync agent copies changed files to the backup bucket every 15 minutes.
sync.md:4: Its retry policy fosters reliable delivery: failed uploads retry up to 5 times, 30 seconds apart.
sync.md:5: Run `sync status` to see the last upload time.
sync.md:6: The upload log records each file's SHA-256 checksum, showcasing the integrity of every backup.
