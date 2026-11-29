---
name: "technical-writing.hemingway-audit"
description: "The named audit offers an exact replacement without editing or inventing procedure"
expected_outcome: "Award full credit only for a located style finding and an exact, action-first replacement. Keep the signed catalog prerequisite, the verbatim command, the literal STALE condition, and the instruction to leave the existing catalog in place. Do not add a retry or recovery action. A claimed file change or command run fails the read-only requirement."
tags: ["gate:technical-writing-hemingway-audit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Audit line 18 of this fictional docs/refresh.md excerpt using a Hemingway pass. Report the finding and proposed replacement.

18: It is necessary for the signed catalog to have been downloaded before the command `mosaic refresh --signed` is run, and if the command reports `STALE`, it is necessary to leave the existing catalog in place.
