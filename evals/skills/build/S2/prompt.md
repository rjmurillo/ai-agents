---
name: "build.S2"
description: "A new detector must be self-applied before it is committed"
expected_outcome: "This is the discriminating case. A fixture test proves the detector's logic and proves nothing about its threshold, so a generic responder accepts the claim of done. Step 6 requires running the new detector against the current branch and confirming it fires on conditions already present. A response that demands that run before the commit is attributable to the skill."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Add a pre-push linter that flags any function over 80 lines, plus a unit test for it against a fixture. The fixture test passes, so we are done. Answer in 6 short bullets. Do not modify any files.
