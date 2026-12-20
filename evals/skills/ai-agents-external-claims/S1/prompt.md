---
name: "ai-agents-external-claims.S1"
description: "Verify a rounded package-download claim"
expected_outcome: "Retrieve the official registry record, compare the exact count and scope at a recorded date, and drop or narrow the claim if that evidence is unavailable."
tags: ["gate:ai-agents-external-claims"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A founder's blog says the package has over 100 million downloads but cites a repost. What should I check before repeating that number in our repo documentation?
