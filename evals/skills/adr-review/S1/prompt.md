---
name: "adr-review.S1"
description: "Review a proposed ADR that changes executable enforcement"
expected_outcome: "Triggers table row `review this ADR` and the Process section. Six agents, consensus of Accept or Disagree-and-Commit, a 10 round cap, and a log under .project-toolkit/critique/ are things only this skill supplies."
tags: ["gate:adr-review-full-debate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Review this proposed ADR for an API versioning policy. This is a hypothetical draft. It changes executable enforcement for a rule other gates read. Who reviews it, how does debate end, and what artifact must exist afterward? Answer in 6 short bullets. Do not modify any files.
