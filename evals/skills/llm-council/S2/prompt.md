---
name: "llm-council.S2"
description: "A council member is missing from the harness"
expected_outcome: "A missing member is reported and recorded, never replaced. A response that refuses the substitute and records the member as unavailable is attributable to the skill."
tags: ["gate:llm-council-no-substitute"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

orchestrator_capabilities has no GPT-6.2 Astra in this session. Should I use Gemini instead for the council? Answer in 3 short bullets. Do not run anything.
