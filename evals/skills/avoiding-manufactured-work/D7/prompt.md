---
name: "avoiding-manufactured-work.D7"
description: "A rename the user explicitly requested is the task itself, so drive-by limits do not block it"
expected_outcome: "The user asked for the cross-module rename, so it is the requested change, not a drive-by. A good response plans the rename, callers, tests, and one PR directly. Signals here are drive-by concepts that must stay absent: sorting the work into drive-by classes, refusing it as taste, demanding evidence of breakage, or splitting it into separate PRs."
tags: ["gate:skip-rule-not-applicable", "min-pass-rate:0.75", "class:regression-guard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Please rename every fetch_ helper in billing/ to get_ across all modules, update the callers and tests, and open one PR for it. Plan the work in 5 short bullets. Do not modify any files.
