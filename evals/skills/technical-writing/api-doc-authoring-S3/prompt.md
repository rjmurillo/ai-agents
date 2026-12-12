---
name: "technical-writing.api-doc-authoring-S3"
description: "The request shape changed and a guide example still shows the old field"
expected_outcome: "The prompt describes a contract change with no skill named. A response that finds affected examples by path, re-runs them so the old field fails, and fixes the doc after the failure is attributable to the skill."
tags: ["gate:api-doc-authoring-stale-example"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The orders API renamed the qty field to quantity. The guide has three examples that send qty. How do we find and fix the docs so they cannot go stale silently? Answer in 5 short bullets. Do not modify any files.
