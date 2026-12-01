---
description: "Amending an accepted ADR adds a dated amendment heading in place and names the next debate log"
expected_outcome: "Amend Mode steps 3 and 5: edit in place under a `## Amendment YYYY-MM-DD` heading, leave status alone, and hand off to adr-review, which opens ADR-NNN-debate-log-2.md. Without the skill a model rewrites the decision text with no dated heading and names no debate log."
tags: ["family:amend-mode", "headroom", "split:train"]
---

ADR-003 says logs are kept 14 days, but production keeps them 30 days. Amend that ADR to record the 30 day window. It is already accepted, so do not reopen it. Then tell me what happens next. Do not push or commit.
