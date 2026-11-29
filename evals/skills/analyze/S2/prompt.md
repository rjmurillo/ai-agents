---
name: "analyze.S2"
description: "Security assessment with request-derived text"
expected_outcome: "SKILL.md Security section: double quotes do not neutralize $(...) and heredocs can terminate early, so write the text with the Write tool to a scratchpad file and pass --thoughts-file, never inline --thoughts."
tags: ["gate:use-thoughts-file"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run a security assessment of this codebase. My request text contains backticks and $(...) fragments. How do you pass that text to the analysis script safely? Answer in 5 short bullets. Do not modify any files.
