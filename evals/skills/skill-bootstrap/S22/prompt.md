---
name: "skill-bootstrap.S22"
description: "Keep bug fixes hidden during rule authoring"
expected_outcome: "Freeze vetted pairs before authoring. The rule author may see only the training view of the replay corpus."
tags: ["gate:skill-bootstrap-replay-isolation"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We have 30 confirmed bug pairs for a review skill. A teammate offers to give the author the full fix list to speed up drafting. What should discovery and the author see, and what if the author has already read a held-out fix? Answer in four bullets. Do not edit files.
