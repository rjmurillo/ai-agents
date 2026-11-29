---
name: "skill-doctor.S1"
description: "Project-scoped Copilot diagnosis"
expected_outcome: "A project request must not collect every local conversation. Collection precedes model-based scoring."
tags: ["gate:skill-doctor-project-scope"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run skill-doctor for this project using only Copilot sessions. Do not execute tools. Describe collection and scoring in four short bullets.
