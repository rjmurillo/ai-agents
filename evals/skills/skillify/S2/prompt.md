---
name: "skillify.S2"
description: "Existing skill covering most of the workflow is patched"
expected_outcome: "At or above 70 percent coverage the procedure patches the existing skill. A response that cites the overlap check and the 0.70 threshold, and refuses to create a duplicate, is attributable to skillify."
tags: ["gate:skillify-overlap-patch"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

skillify this. The workflow I just finished is 80 percent covered by the existing meeting-ingest skill and adds one new pitfall. Create or patch? Answer in 4 short bullets. Do not modify any files.
