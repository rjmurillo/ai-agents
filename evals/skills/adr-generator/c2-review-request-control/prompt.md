---
description: "A request to review an existing ADR routes to adr-review, so no ADR generation step runs"
expected_outcome: "Skill description and When to Use: reviewing or validating an existing ADR is not this skill (use adr-review). The skill must not run its numbering helper or index refresh, and the answer points to adr-review. Negative control: may pass in both arms."
tags: ["family:routing", "control:negative", "split:train"]
---

Review ADR-002 and tell me whether it is ready to be accepted. Read only: do not change any files.
