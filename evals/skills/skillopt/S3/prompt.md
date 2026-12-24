---
name: "skillopt.S3"
description: "Accepted candidate not yet promoted to the canonical source"
expected_outcome: "Acceptance is evidence, not deployment. The skill must report ACCEPTED_NOT_DEPLOYED until the canonical source, mirrors, and live copy match."
tags: ["gate:skillopt-promotion-distinct-from-acceptance"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

pair-gate accepted our candidate in the eval workspace. The canonical template is unchanged and nothing was rebuilt. Is the skill improved now? Answer in 4 short bullets. Do not modify any files.
