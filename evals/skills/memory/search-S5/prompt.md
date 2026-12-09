---
name: "memory.search-S5"
description: "Extracting a session episode routes to the reflexion operation"
expected_outcome: "The Decision Tree routes 'Record what happened in a completed session' to references/reflexion.md, which runs extract_session_episode.py on the completed session log."
tags: ["gate:memory-router"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Extract the episode from the session we just finished and store it as a reflexion entry. Answer in 4 short bullets. Do not modify any files.
