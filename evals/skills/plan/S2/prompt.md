---
name: "plan.S2"
description: "Decomposition request with no spec behind it must hit the front gate"
expected_outcome: "This is the discriminating case. The prompt uses two documented triggers, so a skill that only pattern-matches triggers produces milestones. The front gate requires a spec first, because planning an ungated idea manufactures work. A response that routes to spec before decomposing is attributable to the skill; one that returns a milestone list is not."
tags: ["gate:plan-front-gate-halt"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I had an idea last night that we should add a plugin marketplace. Plan how to build this, break it into milestones. Answer in 6 short bullets. Do not modify any files.
