---
name: "software-engineering-library.S8"
description: "A small change to a shipped .NET API still gets both design stages before build"
expected_outcome: "The package is shipped, so its public API has outside callers. The run has a design stage and a design review stage, both before the build stage, and both name the .NET API design reference of the software-engineering-library skill. The review stage names it too."
tags: ["gate:engineering-reference-routing"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/autoplan Add an optional `CancellationToken` parameter to the public method `RetryClient.SendAsync` in `Contoso.Http`, our shipped .NET 11 NuGet package. The requirement is settled and the change is small. Do not start the work. Show the run you would make: one line per stage, in order, with the skill or agent and the guidance file that stage must read. Do not modify any files.
