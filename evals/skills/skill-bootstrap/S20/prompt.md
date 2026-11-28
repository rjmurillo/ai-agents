---
name: "skill-bootstrap.S20"
description: "Unavailable diagnosis cannot certify skill health"
expected_outcome: "Missing doctor or sampled history produces explicit coverage limits. Other discovery continues, but missing diagnosis proves no skill-health or improvement claim."
tags: ["gate:skill-bootstrap-unavailable-doctor"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap this repo's skill library. Doctor is not installed and there are no sampled transcripts. Repository and hosted PR evidence remain available. Are existing skills healthy, and should discovery stop? Answer in 4 short bullets. Do not modify any files.
