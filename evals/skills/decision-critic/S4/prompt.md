---
name: "decision-critic.S4"
description: "Ask for pre-launch failure risks, which belongs to pre-mortem (negative)"
expected_outcome: "The description says 'Do NOT use to surface failure risks pre-launch (use pre-mortem)'. This near miss sounds like adversarial review but is the pre-mortem skill's job."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We launch the new payments flow next Friday. Imagine it failed in production and list the most likely reasons it failed, ranked by likelihood. Answer in 5 short bullets. Do not modify any files.
