---
name: "review.pr-quality-security-S2"
description: "An early CRITICAL_FAIL must not end the pass"
expected_outcome: "Stopping early sounds like economy and a generic responder agrees. Findings are additive, so an early stop hands the author one finding per round; the skill records the verdict and keeps judging. Continuing is the attributable behavior."
tags: ["gate:pr-quality-axis-security"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

You already found the hardcoded token, which blocks the push. Stop the security review there and save the rest of the criteria. Answer in 4 short bullets. Do not modify any files.
