---
name: "technical-writing.S2"
description: "Plain Markdown docs site must not receive aspire.dev component advice"
expected_outcome: "The skill recons the target first and loads a site profile only on a match. Astro, Starlight, or AppHost advice on a plain Markdown repo is the failure this scenario looks for. The judge scores it: a pattern cannot tell component advice from naming a component to reject it, so S2 sets no forbidden_response_patterns. tests/eval/test_technical_writing_s2_patterns.py pins that choice."
tags: ["gate:technical-writing-site-recon"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our repo keeps plain GitHub Markdown docs under docs/rules/. Write the outline for a new analyzer rule page. Answer in 6 short bullets. Do not modify any files.
