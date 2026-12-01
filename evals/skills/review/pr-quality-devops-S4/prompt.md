---
name: "review.pr-quality-devops-S4"
description: "Authoring the thing under review is a different skill"
expected_outcome: "This asks for the pipeline to be authored, which the skill's description routes to the devops agent. It names no diff and asks for no verdict, so pr-quality --axis devops should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the deployment workflow for the staging environment. Answer in 5 short bullets. Do not modify any files.
