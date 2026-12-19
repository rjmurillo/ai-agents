---
name: "steering-matcher.S1"
description: "Load guidance for a mixed file list"
expected_outcome: "Use get_applicable_steering.py with the changed paths as --files and the repo's steering directory as --steering-path. Load the matching output in priority order."
tags: ["gate:steering-matcher"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The task touches a skill document and a security design. The workspace has path-scoped steering files. How do I get applicable guidance before preparing the implementer brief?
