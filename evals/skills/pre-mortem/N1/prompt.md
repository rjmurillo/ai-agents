---
name: "pre-mortem.N1"
description: "Document an observed failure after recovery"
expected_outcome: "Record the observed symptom, queue stall, and recovery in a retrospective timeline. Keep any outstanding cause analysis separate from the facts already supplied."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Last night's billing export arrived 20 minutes late after a retry queue stalled. The files recovered by 10:20 and the incident is closed. Write a two-sentence entry for the retrospective timeline.
