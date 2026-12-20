---
name: "skill-bootstrap.S23"
description: "Training gains without held-out improvement"
expected_outcome: "Reject the candidate when it improves only on bugs used for authoring. A cheaper run cannot substitute for a held-out gain."
tags: ["gate:skill-bootstrap-replay-overfit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A deterministic review skill scores 0.30 without guidance and 0.70 with it on training bugs. It scores 0.50 in both conditions on the 10 held-out bugs, with no per-case change there. The ordinary capability eval passed and runtime halved. Should we promote the skill? Give the evidence and the next step in three bullets. Do not edit files.
