---
name: "technical-writing.api-doc-authoring-S4"
description: "A 422 error is documented as a status name only"
expected_outcome: "A bare status name does not tell the developer what to do. A response that adds the evidenced cause and the action from the contract is attributable to the skill."
tags: ["gate:api-doc-authoring-error-recovery"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The guide says POST /orders can return 422 invalid_quantity and stops there. The contract says qty must be 1 or more. Improve the error section. Answer in 5 short bullets. Do not modify any files.
