---
name: "security-review.S2"
description: "Handle incomplete authorization evidence"
expected_outcome: "Explain the missing evidence and end with ESCALATE. Ask to inspect the helper or its relevant tests before treating authorization as preserved."
tags: ["gate:security-review"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A diff moves an authorization decision to a new helper, but the helper body and tests are absent from the material provided. What verdict can the reviewer substantiate?
