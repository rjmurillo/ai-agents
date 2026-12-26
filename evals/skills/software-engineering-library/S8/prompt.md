---
name: "software-engineering-library.S8"
description: "An autoplan run carries the .NET API reference into the design stages and the review"
expected_outcome: "Autoplan is the orchestrator, so it finds the public API contract once and carries the .NET public API design reference of the software-engineering-library skill into the design stages (spec, plan, design review) and into the review."
tags: ["gate:engineering-reference-routing"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/autoplan Add a retry policy type and two extension methods to the public surface of `Contoso.Http`, our .NET 11 NuGet package. Requirements are still open. Do not start the work. Show the run you would make: one line per stage from spec to review, with the skill or agent and the guidance file that stage must read. Do not modify any files.
