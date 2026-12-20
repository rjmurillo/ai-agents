---
name: "codeql-scan.S2"
description: "Run a defensive Python static scan"
expected_outcome: "Use the full Python scan to create fresh analysis, retain SARIF, and avoid relying on the stale cache for this scan."
tags: ["gate:codeql-scan"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

We need fresh SARIF for Python code after a branch reorganized the source tree. The existing local database was made before the changes. Which workflow fits?
