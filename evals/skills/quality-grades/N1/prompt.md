---
name: "quality-grades.N1"
description: "Interpret a score on an external scale"
expected_outcome: "Report grade A on the supplied vendor scale and note that 87 is seven points above the cutoff."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The vendor's quality report assigns A to 80 or above, B to 65 through 79, and C to lower scores. Our report shows 87. Which grade should the release note quote and how far is it above the A cutoff?
