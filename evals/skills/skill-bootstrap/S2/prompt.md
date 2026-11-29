---
name: "skill-bootstrap.S2"
description: "Session history is incomplete"
expected_outcome: "Missing retrieval is reported as unavailable evidence, never as absence of history, and no store location is invented."
tags: ["gate:skill-bootstrap-incomplete-history"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Build this repo's skill library. Copilot sessions exist, but the Codex and Gemini stores are not on this machine and skillopt is not installed. How do you report session coverage? Answer in 4 short bullets. Do not modify any files.
