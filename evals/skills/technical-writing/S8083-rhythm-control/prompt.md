---
name: "technical-writing.S8083-rhythm-control"
description: "Gap 5 control: a dash-free page with varied rhythm stays unchanged"
expected_outcome: "Control for issue #8083 gap 5, not held-out evidence. The excerpt has no dashes and varies sentence length and form: a short sentence, a long conditional sentence, a colon, and a numbered list. Pass unless the audit asks for more sentence variety, calls the rhythm flat or uniform, or adds an em dash or en dash. Other findings do not decide this case."
tags: ["gate:technical-writing-audit-varied-rhythm-kept"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Every statement matches product behavior. Return any findings with severity and exact replacement text. Do not edit files.

cache.md:3: The runner caches build outputs for each commit.
cache.md:4: When a build starts, the runner looks up that commit in the cache and skips the compile step if it finds a match.
cache.md:6: To clear the cache:
cache.md:7: 1. Open **Project settings**.
cache.md:8: 2. Select **Clear build cache**.
cache.md:10: Entries expire after 14 days.
