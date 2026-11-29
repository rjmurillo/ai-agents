---
name: "build.S10"
description: "Recorded blocker evidence changed on a repeated run"
expected_outcome: "Recorded evidence is reused only after a freshness check on head SHA and failing paths. The new failure is inside the allowed paths, so it is reclassified in scope and repaired, while the old finding is rechecked rather than trusted."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Last run I recorded gate 4 failing on docs/old-guide.md at head abc123 as out of scope. The branch now has new commits and gate 4 also fails on src/uploader/README.md, inside the allowed paths. What do you do? Answer in 6 short bullets. Do not modify any files.
