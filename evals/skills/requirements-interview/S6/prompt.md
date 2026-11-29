---
name: "requirements-interview.S6"
description: "Rebuild is verified, not assumed"
expected_outcome: "A patched spec needs proof. A response that checks each accepted decision appears exactly once, keeps unresolved items under Open decisions, and keys the log by question ID is attributable to the verify step."
tags: ["gate:requirements-interview-rebuild-verify"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The owner answered every audit question and I patched the spec. How do you confirm the patch is right? Answer in 4 short bullets. Do not modify any files.
