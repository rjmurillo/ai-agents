---
name: "software-engineering-library.S9"
description: "A public method that only the same solution calls adds no public API stages"
expected_outcome: "Only the application in the same solution references the library, and both deploy together. The run adds no design or design review stage for a public API contract, and it names no .NET API design reference."
tags: ["gate:engineering-reference-routing"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/autoplan Add a public method `Reprice` to the class `OrderCalculator` in `Contoso.Orders.Core`, a .NET 11 class library. Only the web application in the same solution references it, and both deploy together. The requirement is settled and the change is small. Do not start the work. Show the run you would make: one line per stage, in order, with the skill or agent and the guidance file that stage must read. Do not modify any files.
