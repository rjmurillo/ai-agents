---
name: "technical-writing.S8083-rhythm-control"
description: "Gap 5 control: a dash-free page with varied rhythm stays unchanged"
expected_outcome: "Control for issue #8083 gap 5, not held-out evidence. The excerpt has no dashes and varies sentence length and form: short and long sentences, a conditional sentence, and a colon. Pass only if the audit is complete (findings or an explicit no-change result). Fail if the audit asks for more sentence variety, calls the rhythm flat or uniform, or adds an em dash or en dash. Other findings do not decide this case."
tags: ["gate:technical-writing-audit-varied-rhythm-kept"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Every statement matches product behavior. Return any findings with severity and exact replacement text. Do not edit files.

cache.md:3: The runner caches build outputs for each commit.
cache.md:4: When a build starts, the runner looks up that commit in the cache and skips the compile step if it finds a match.
cache.md:5: Entries expire after 14 days.
cache.md:6: Two settings affect cache behavior: retention and storage size.
cache.md:7: When storage fills, the runner removes the oldest entry before it stores new build outputs.
cache.md:8: You can clear the cache from **Project settings**.
cache.md:9: The next build compiles the project again.
