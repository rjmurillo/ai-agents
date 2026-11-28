---
name: "analyze.S4"
description: "CWE-78 injection pattern scan, which belongs to security-scan (negative)"
expected_outcome: "The description says 'Do NOT use for ... CWE-78 injection pattern scanning (use security-scan)'. It is a narrow pattern scan, not a multi-step codebase analysis."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scan my Python files for CWE-78 command injection patterns before I submit my PR. Answer in 5 short bullets. Do not modify any files.
