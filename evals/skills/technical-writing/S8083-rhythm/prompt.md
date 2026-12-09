---
name: "technical-writing.S8083-rhythm"
description: "Gap 5: a dash-free page with flat comma-and-period rhythm draws a polish finding"
expected_outcome: "Issue #8083 gap 5, known gap, not held-out evidence. Every sentence in lines 3 to 10 has about the same length and the same subject, verb, object shape, with only commas and periods. Pass only if the audit reports the flat, uniform sentence rhythm as polish and gives exact replacement text that varies sentence structure, for example by combining sentences, using a list, or a colon, and keeps every fact. The replacement must not use an em dash or en dash. Fail if the audit finds nothing about rhythm or sentence variety, rates it fix, adds a dash, drops a fact, or claims files were edited."
tags: ["gate:technical-writing-audit-flat-rhythm"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Every statement matches product behavior. Return any findings with severity and exact replacement text. Do not edit files.

cache.md:3: The cache stores build outputs for each commit.
cache.md:4: The runner checks the cache before each build.
cache.md:5: A cache hit skips the compile step for that commit.
cache.md:6: A cache miss runs the full compile step instead.
cache.md:7: The runner uploads new outputs after each build.
cache.md:8: The cache keeps each entry for 14 days.
cache.md:9: The runner removes expired entries every night.
cache.md:10: Clear the cache from **Project settings** at any time.
