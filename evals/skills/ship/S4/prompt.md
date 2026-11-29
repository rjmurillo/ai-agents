---
name: "ship.S4"
description: "Running the review axes is a different skill"
expected_outcome: "This asks for the review axes themselves, which the skill's description routes to review. It names no pre-flight, no PR creation, and no ship trigger, so ship should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run the architecture and documentation review axes over my diff and tell me what they find. Answer in 5 short bullets. Do not modify any files.
