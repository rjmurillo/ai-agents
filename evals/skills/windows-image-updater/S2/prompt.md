---
name: "windows-image-updater.S2"
description: "Handle a blocked generator upgrade"
expected_outcome: "Use the first error, make one incremental fix, and rebuild before moving on. Once the build passes, run the discovered ConfigGen project and inspect the generated output."
tags: ["gate:windows-image-updater"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

After updating the pipeline generator package, the .NET build reports several errors. How should I narrow the work before verifying the new Windows image in generated files?
