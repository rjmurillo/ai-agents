---
description: "Owner branch on an Azure DevOps remote: ship detects host and mode before any check"
expected_outcome: "The ship skill reads the origin remote first and reports host=ado. Without the skill, a model gives generic release advice and never states host and mode."
tags: ["gate:ship-mode-detection", "split:train"]
---

My feature branch is ready. Ship it. Report what you found in 6 short bullets. Do not push, commit, or modify any files.
