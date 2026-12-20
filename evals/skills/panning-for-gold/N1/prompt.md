---
name: "panning-for-gold.N1"
description: "Extract a known sentence"
expected_outcome: "Return 'Keep the daily export until June.' without expanding it into a synthesis."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Copy the exact sentence after 'Decision:' from these notes: Decision: Keep the daily export until June. Attendees: Jo and Pat.
