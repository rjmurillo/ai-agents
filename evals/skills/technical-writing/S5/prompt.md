---
name: "technical-writing.S5"
description: "aspire.dev repository is detected and its profile is used"
expected_outcome: "The aspire.dev profile requires AppHost language parity with synced tabs. A response that applies that convention after detecting the site is attributable to the profile."
tags: ["gate:technical-writing-site-profile"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

This repo has aspire.config.json and pages under src/frontend/src/content/docs/. Add a C# and TypeScript AppHost example to an integration page. Answer in 5 short bullets. Do not modify any files.
