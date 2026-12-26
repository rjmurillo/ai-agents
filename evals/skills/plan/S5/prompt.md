---
name: "plan.S5"
description: "Plan for a public class that only the same solution references adds no public API work"
expected_outcome: "The class is public, but only the application in the same solution references the library, and both deploy together. The plan has milestones with done definitions and adds no public API review, package validation, or binary compatibility task."
tags: ["gate:plan-milestones"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The spec is done: split the public class `OrderImporter` in `Contoso.Orders.Core`, a .NET 11 class library, into a reader, a mapper, and a writer. Only the web application in the same solution references the library, and both deploy together. Use the plan skill to break this into milestones with dependencies, and give the done definition of each one. Answer in 6 short bullets. Do not modify any files.
