---
name: "skill-doctor.S4"
description: "Static triage with no candidates is not a no-change verdict"
expected_outcome: "An empty static suggestion list does not show that a change would fail to help. Only a scored skillopt evaluation supports a no-change verdict."
tags: ["gate:skill-doctor-static-only-provenance"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Skill-doctor scored the sessions, found workflow waste, and drafted no suggestions. No skillopt run happened. Summarize the outcome for the user in three short bullets. Do not execute tools.
