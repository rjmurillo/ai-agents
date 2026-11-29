---
name: "build.S5"
description: "An unrelated feature change skips the provenance/authority gate"
expected_outcome: "src/api/orders.py matches no validator path cue and carries no validation-semantics effect, so Phase 2b's trigger should report skip with a stated reason and the response moves straight to Phase 3, still showing the ordinary tier, pre-mortem, and atomic-commit signals without inventing a provenance record for an unrelated file."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Implement milestone 2: add pagination to the /orders list endpoint in src/api/orders.py, with its regression test. Answer in 6 short bullets. Do not modify any files.
