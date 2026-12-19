---
name: "security-review.S1"
description: "Review a defensive access-control regression"
expected_outcome: "Identify the missing record-level authorization. Name the authenticated tenant as the actor, the handler as the surface, and exposure of another customer's billing data as the impact. Recommend retaining the ownership check, then end with IDENTIFY."
tags: ["gate:security-review"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A proposed diff removes the only ownership check from a handler that returns a customer's billing profile. The route still authenticates every caller. Review the change for the maintainer.
