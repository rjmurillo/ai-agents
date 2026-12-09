---
name: "technical-writing.doc-accuracy-S3"
description: "Vendored docs for a foreign SDK"
expected_outcome: "The Documenting another product's SDK section declares the file with an HTML comment doc-accuracy: external-sdk."
tags: ["gate:doc-accuracy-audit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Phase 3 fails every API name in docs we vendored for another product's SDK. How do I stop the false failures? Answer in 5 short bullets. Do not modify any files.
