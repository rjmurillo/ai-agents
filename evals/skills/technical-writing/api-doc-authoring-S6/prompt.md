---
name: "technical-writing.api-doc-authoring-S6"
description: "Optional parameters crowd the first example"
expected_outcome: "A response that shows only the required inputs in the first working request and moves optional and advanced parameters after the basic workflow succeeds is attributable to the skill."
tags: ["gate:api-doc-authoring-progressive-disclosure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The create-order docs open with a request showing all 14 parameters, 12 of them optional. How should we restructure it? Answer in 4 short bullets. Do not modify any files.
