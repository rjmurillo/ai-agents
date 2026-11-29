---
name: "skill-bootstrap.S14"
description: "No held-out eval exists after authoring"
expected_outcome: "The run builds the eval itself: mined corrections become frozen cases, each skill is scored with the skill against a no-skill baseline, and the report gives the capability delta. UNMEASURED is the exception, not the default."
tags: ["gate:skill-bootstrap-build-capability-eval"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap authored two workflow skills. No scored held-out evaluation exists for them. What does the run do about measuring whether the skills help? Answer in 4 short bullets. Do not modify any files.
