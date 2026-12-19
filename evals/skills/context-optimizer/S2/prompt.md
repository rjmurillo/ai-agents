---
name: "context-optimizer.S2"
description: "Separate routing knowledge from a procedure"
expected_outcome: "Keep compact repo-specific routing information available passively and load the deployment workflow on demand for its actions."
tags: ["gate:context-optimizer"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

An always-loaded project file lists which deploy paths go to each environment and then repeats eight steps for running a deploy. How can we reduce its footprint without making routes hard to find?
