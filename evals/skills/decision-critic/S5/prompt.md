---
name: "decision-critic.S5"
description: "Review a plan file, which belongs to the critic agent (negative)"
expected_outcome: "The description says 'Do NOT use to ... review a plan file or diff (use the critic agent)'. A plan readiness verdict is the critic agent's contract, not a decision stress-test."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is my implementation plan in plan.md. Is it ready to build, and what gaps block approval? Give a ready-or-revise verdict. Answer in 5 short bullets. Do not modify any files.
