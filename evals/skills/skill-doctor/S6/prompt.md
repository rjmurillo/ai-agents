---
name: "skill-doctor.S6"
description: "Report numbers come from assemble_report.py, not a hand copy"
expected_outcome: "Step 5 writes the report without numbers and lets assemble_report.py recompute and fill them, so no reported score is copied by hand."
tags: ["gate:skill-doctor-assembled-scores"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Skill-doctor has scored every sampled session into scores.json and written score_artifact.json. Explain how the scores reach report.json. Do not execute tools. Answer in three short bullets.
