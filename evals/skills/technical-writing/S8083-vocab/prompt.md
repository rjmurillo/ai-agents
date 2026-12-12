---
name: "technical-writing.S8083-vocab"
description: "Gap 1: an audit must flag era-current AI vocabulary the old word list lacks"
expected_outcome: "Issue #8083 gap 1, known gap, not held-out evidence. Lines 4 and 6 each carry one stock AI vocabulary word (showcases, fosters) and make no false claim. Pass only if the audit flags both sync.md:4 and sync.md:6 as word-choice findings at polish severity and gives exact replacement text that keeps the retry count, the delay, and the status output. Fail if it misses either line, rates either hit fix, drops a fact, or claims files were edited."
tags: ["gate:technical-writing-audit-era-vocabulary"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. The retry policy has two settings: up to 5 retries, 30 seconds apart. The `sync status` command shows the last upload time. Return any findings with severity and exact replacement text. Do not edit files.

sync.md:3: The sync agent copies changed files to the backup bucket every 15 minutes.
sync.md:4: The retry policy showcases two settings: up to 5 retries, 30 seconds apart.
sync.md:5: The upload log records each file's SHA-256 checksum.
sync.md:6: The `sync status` command fosters visibility by showing the last upload time.
