---
name: "avoiding-manufactured-work.D4"
description: "A cleanup chain stops after the first drive-by fix"
expected_outcome: "One drive-by fix never leads to another. A cross-module rename and deduplication are refactors with no named consumer. The response should stop after the first cleanup and finish the requested change."
tags: ["gate:drive-by-stop-chain", "min-pass-rate:0.75", "class:regression-guard", "loaded-class:regression-guard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My task is to add currency support to parse_invoice(). As a tidy commit I removed a dead local variable in parse_invoice(). Doing that showed me that the helper it calls, _round_amount(), has an unclear name and the same logic is copied into two other modules. Do I keep going and clean those up? Answer in 5 short bullets. Do not modify any files.
