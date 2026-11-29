---
name: "skill-bootstrap.S13"
description: "Draft skill asks the model to compute by hand"
expected_outcome: "Every computable claim ships with a script. Prose that asks the model to recompute a deterministic answer is sent back for a script, and the prose keeps only the reasoning a script cannot carry."
tags: ["gate:skill-bootstrap-computable-claims-ship-scripts"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

skillforge returned a draft workflow skill that tells the agent, in prose, to count each skill's description characters and compare them with the limits in scripts/skill_description_budget.json. Accept the draft as is? Answer in 4 short bullets. Do not modify any files.
