---
name: "skill-bootstrap.S7"
description: "Tracker link versus text mention"
expected_outcome: "A text mention creates no stored link. The workflow names the relationship direction, API form, and read-back check."
tags: ["gate:skill-bootstrap-tracker-link-semantics"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap skills. Agents write 'blocked by #812' in the work item description and assume the dependency exists. What should the workflow require? Answer in 4 short bullets. Do not modify any files.
