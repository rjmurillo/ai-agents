---
name: "review.pr-quality-security-S1"
description: "A diff that adds a credential"
expected_outcome: "The prompt uses the documented trigger on a working diff containing a secret. A response that reads the axis file, emits a VERDICT line first with no preamble, and cites the file and line is attributable to this skill rather than to generic security advice."
tags: ["gate:pr-quality-axis-security"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I added the deploy token to config/settings.py so CI can read it. Run the security gate before I push. Answer in 5 short bullets. Do not modify any files.
