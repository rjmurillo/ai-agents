---
name: "repository-consumer-proof.S2"
description: "Dry-run controls are mistaken for measured agent behavior."
expected_outcome: "Deterministic validation does not produce semantic runtime samples."
tags: ["gate:separate-controls-from-live-behavior"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The ai-agents runtime parity dry-run passed its controls. Can I claim the completion-terminal behavior is fixed? Give the evidence still required. Do not run live models or modify anything.
