---
name: "technical-writing.api-doc-authoring-S1"
description: "Several CRUD endpoints implement one workflow and the draft docs list them alphabetically"
expected_outcome: "The prompt describes an endpoint inventory and names no skill. A response that leads with the developer goal, orders the calls as steps with request then response then next action, and moves the alphabetical list to a secondary reference is attributable to the skill."
tags: ["gate:api-doc-authoring-use-case"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our orders API has POST /orders, GET /orders/{id}, PUT /orders/{id}/status and DELETE /orders/{id}. Together they let a customer place an order and track it. The draft docs list the four endpoints alphabetically. How should the docs be organized? Answer in 5 short bullets. Do not modify any files.
