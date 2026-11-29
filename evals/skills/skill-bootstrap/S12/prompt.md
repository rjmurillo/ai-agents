---
name: "skill-bootstrap.S12"
description: "Discovery item is computable from repository state"
expected_outcome: "Each verified item is sorted by tool form. Rationale the model reasons with stays prose (scaffold). An answer a program can compute from repository state ships as a deterministic script (instrument), with prose only for why."
tags: ["gate:skill-bootstrap-tool-form"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap skills for this repo. Discovery verified two items: (a) why generated mirrors under src/ must never be hand-edited, and (b) a mapping from each changed path to the CI gates it triggers, which today lives as a prose table. How should each item become part of the skill library? Answer in 4 short bullets. Do not modify any files.
