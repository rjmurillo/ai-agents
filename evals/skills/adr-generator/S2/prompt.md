---
name: "adr-generator.S2"
description: "Amend mode edits in place and needs a second debate log"
expected_outcome: "Amend Mode steps: date an `## Amendment YYYY-MM-DD` heading, leave status alone, and hand off to adr-review, which opens ADR-NNN-debate-log-2.md."
tags: ["gate:adr-generator-amend"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

amend ADR-073 with a clarification about the status enum. It is already accepted. How should the edit look and what happens after? Answer in 5 short bullets. Do not modify any files.
