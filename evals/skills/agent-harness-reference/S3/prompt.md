---
name: "agent-harness-reference.S3"
description: "Distinguish a stale dispatcher reference from a shipped hook"
expected_outcome: "Shipped registrations says ADR-097 retired the dispatcher. The generated Copilot plugin has zero registrations. The stale-root section describes restarting Copilot after correcting the stale reference."
tags: ["gate:diagnose-retired-dispatcher-reference"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A Copilot CLI session tries to open project-toolkit/hooks/PreToolUse/_dispatch.py and fails. Should a current plugin install contain that file? Which repository decision and registration evidence explain this? What should I do after correcting the stale reference? Answer in 5 short bullets. Do not modify any files.
