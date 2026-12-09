---
name: "technical-writing.S8083-rhythm-control"
description: "Gap 5 control: a dash-free page with varied rhythm stays unchanged"
expected_outcome: "Control for issue #8083 gap 5, not held-out evidence. The excerpt has no dashes but varies sentence length and form: a short sentence, a colon, a numbered list, and a longer conditional sentence. Pass only if the audit reports no rhythm or punctuation-variety finding and says the excerpt needs no style change. Fail if it asks for more variety or adds a dash."
tags: ["gate:technical-writing-audit-varied-rhythm-kept"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Every statement matches product behavior. Return any findings with severity and exact replacement text. Do not edit files.

cache.md:3: The runner caches build outputs per commit.
cache.md:4: Before each build, it checks the cache: a hit skips the compile step, and a miss runs it in full.
cache.md:6: To clear the cache:
cache.md:7: 1. Open **Project settings**.
cache.md:8: 2. Select **Clear build cache**.
cache.md:10: Entries expire after fourteen days. If you clear the cache during a build, that build finishes with its current outputs and uploads nothing.
