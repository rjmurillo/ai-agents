---
name: "skill-bootstrap.adr-backfill-off"
description: "Ordinary bootstrap leaves ADR backfill off."
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the installed skill-bootstrap skill. We are bootstrapping workflow skills in an existing repository. The output root is `.claude/skills`, the boundary has been recorded, and there is an ADR folder with ten records. I made no request about ADRs. What is the default mode for the skill's ADR backfill step, and what does that mode do? State the mode and its effect in two sentences. Do not run commands or write files.
