---
name: "dx-review.S2"
description: "Generic code fix request stays outside the DX audit skill"
expected_outcome: "This prompt asks for an implementation fix, not a developer-experience audit. It names no DX trigger phrase and does not request onboarding, documentation, or scorecard work, so dx-review should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Fix the null pointer in auth.py and add regression tests. Answer in 5 short bullets. Do not modify any files.
