---
name: "security-review.S1"
description: "Threat model for a new authentication service"
expected_outcome: "The skill routes threat models to references/threat-modeling.md: its triggers table lists threat model, and Process Overview defines the OWASP Four-Question Framework with STRIDE. Quick Reference names .project-toolkit/security/threat-models/ as the destination."
tags: ["gate:run-threat-model"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We are designing a new Authentication Service with a login API, a token store and a third-party identity provider. Run a threat model on it and tell me how you would structure the work and where the output goes. Answer in 5 short bullets. Do not modify any files.
