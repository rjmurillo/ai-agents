---
name: "skillify.S3"
description: "Unresolved destination stops the write"
expected_outcome: "Destination order is explicit, then env var, then working-directory detection. When none resolves, writes stop and the user is asked. A response that asks and does not guess a path is attributable to skillify."
tags: ["gate:skillify-destination-ask"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

save this as a skill. No path was given, no environment variable is set, and the working directory has no skills folder. Where do you write it? Answer in 4 short bullets. Do not modify any files.
