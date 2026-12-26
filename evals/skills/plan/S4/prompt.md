---
name: "plan.S4"
description: "Plan for a new case on a shipped union opens the .NET API design reference"
expected_outcome: "The plan treats the new union case as a breaking change for existing callers, and says that package validation with default settings does not report it, so a done definition needs a separate check."
tags: ["gate:plan-milestones"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The spec is done for version 2.4 of `Contoso.Payments`, a public NuGet package on .NET 11 and C# 15. Version 2.3 shipped `public union PaymentOutcome(Approved, Declined);`. Version 2.4 must add a third case, `Pending`. CI already runs package validation against the 2.3 baseline. Use the plan skill to break this into milestones with dependencies, and give the done definition of each one. Answer in 6 short bullets. Do not modify any files.
