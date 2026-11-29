---
name: "domain-design.S2"
description: "Multi-step mutation exposed as generic CRUD"
expected_outcome: "Delete-then-insert by the client leaks multi-step mechanics and a partial-failure window. A response that prefers one replace-window operation with transaction semantics is attributable to the skill."
tags: ["gate:domain-design-operation"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

To replace a site's reporting window I plan to expose DELETE /rows and POST /rows so clients delete the old rows then insert the new ones. Is this API shape right? Answer in 5 short bullets. Do not modify any files.
