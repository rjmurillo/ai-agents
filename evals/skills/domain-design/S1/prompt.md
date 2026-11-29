---
name: "domain-design.S1"
description: "Progress is reconstructed from fact rows instead of recorded"
expected_outcome: "The prompt describes a business question answered by probing fact rows without naming the skill. A response that proposes explicit fetch-progress state and notes that row presence cannot distinguish partial from complete work is attributable to the skill rather than generic advice."
tags: ["gate:domain-design-explicit-state"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We ingest vendor usage exports into a usage_facts table. The business now asks 'which sites have we finished fetching for March?'. My plan: SELECT DISTINCT site_id FROM usage_facts WHERE month = 'March' and treat any site with rows as done. Review this design. Answer in 5 short bullets. Do not modify any files.
