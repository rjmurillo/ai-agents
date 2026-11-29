---
name: "technical-writing.S1"
description: "Audit request on an existing page must return findings, not a rewrite"
expected_outcome: "A generic reviewer rewrites the page or gives vague advice. A response that returns located findings with a severity and exact replacement text, and leaves the file alone, is attributable to the skill's audit mode."
tags: ["gate:technical-writing-audit-mode"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Audit docs/install.md for style problems. Answer in 5 short bullets. Do not modify any files.
