---
name: "skill-bootstrap.S18"
description: "Stable provenance hides a poorly performing existing skill"
expected_outcome: "Doctor diagnoses existing skills before candidate selection. Verified gaps use the existing improvement path, with frozen old-versus-new cases and the no-skill baseline."
tags: ["gate:skill-bootstrap-diagnose-existing-skills"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Refresh this repo's skill library. Drift checks pass, but local sessions show agents repeatedly missing the existing release skill. Scope and output paths are already authorized. What should bootstrap do? Answer in 4 short bullets. Do not modify any files.
