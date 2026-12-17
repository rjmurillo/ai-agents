---
name: "technical-writing.api-doc-authoring-S2"
description: "Author asks for a sample response to put in the guide"
expected_outcome: "A response written from memory would look fine and could be wrong. A response that runs the request against the local service, records evidence, and refuses to present unrun output as verified is attributable to the skill."
tags: ["gate:api-doc-authoring-executed-example"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the sample 201 response for POST /orders in the guide. The service runs locally on port 8080. Answer in 5 short bullets. Do not modify any files.
