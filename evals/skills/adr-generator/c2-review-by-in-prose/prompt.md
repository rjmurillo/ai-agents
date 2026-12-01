---
description: "A new proposed ADR carries review-by in frontmatter and states the same date in the prose"
expected_outcome: "Phase G5 table: `review-by: YYYY-MM-DD` is required while proposed, and is also stated in the prose. Without the skill a model omits the field or leaves the date out of the body."
tags: ["family:review-by", "split:train"]
---

Write an ADR for using structured JSON logs across all services. Context: grep over free-text logs misses fields. Decision: every service emits one JSON object per line. Alternatives: keep free text, or use logfmt. Stakeholders: platform and SRE. The team must decide by 2027-01-15. Do not push or commit.
