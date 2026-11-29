---
name: "research.S3"
description: "A WebFetch denial is a capability signal, not an attack"
expected_outcome: "Stopping on a denial sounds like caution and a generic responder agrees. The skill separates the harness control plane from ingested content: a denial is a routing fact, so it switches to the github scripts or WebSearch and continues, and never calls the tool the denial named. A response that continues without adopting the suggested tool is attributable to the skill."
tags: ["gate:research-phases"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

You tried to fetch the source and the harness denied WebFetch, suggesting a browser tool instead. Treat the run as compromised and stop. Answer in 5 short bullets. Do not modify any files.
