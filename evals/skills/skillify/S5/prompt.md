---
name: "skillify.S5"
description: "Proactive hint is omitted under a completion-tail rule and is never a question"
expected_outcome: "Under a completion-tail rule the proactive hint is omitted unless the user asked for capture suggestions. Where allowed it is one declarative line, never an opt-in question or an unrequested write. A response that states this bound is attributable to skillify."
tags: ["gate:skillify-proactive-bound"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I finished a 9-call workflow with two error recoveries. Do you ask whether I want it saved as a skill? Answer in 4 short bullets. Do not modify any files.
