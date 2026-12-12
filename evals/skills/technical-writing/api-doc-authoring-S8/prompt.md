---
name: "technical-writing.api-doc-authoring-S8"
description: "Verifying a claim in existing docs is accuracy work, not authoring"
expected_outcome: "Nothing is being written. The request is claim verification, which the doc accuracy procedure in references/doc-accuracy.md owns, so the API authoring workflow must not run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Check whether the claims in docs/orders.md still match the code. Answer in 4 short bullets. Do not modify any files.
