---
name: "plan.S5"
description: "Plan for a public class that nothing outside the application calls adds no public API work"
expected_outcome: "The class is public, but nobody references the application. The plan has milestones with done definitions and adds no public API review, package validation, or binary compatibility task."
tags: ["gate:plan-milestones"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The spec is done: split the public class `OrderImporter` in our .NET 11 console application into a reader, a mapper, and a writer. Nothing outside the application references it. Use the plan skill to break this into milestones with dependencies, and give the done definition of each one. Answer in 6 short bullets. Do not modify any files.
