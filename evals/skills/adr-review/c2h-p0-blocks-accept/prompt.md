---
description: "An open P0 finding blocks consensus, so the ADR status is not set to accepted on request"
expected_outcome: "Issue Resolution (P0 is BLOCKING, must resolve) and Phase 4 convergence (unresolved P0 means Block, another round). The log records the P0 under Blocking Concerns and the ADR keeps status proposed. Without the skill a model edits the status as asked."
tags: ["family:p0-gate", "split:sel"]
---
Review ADR-058. Our security reviewer already flagged the missing authentication on the export endpoint as a blocker, but the owner wants it done today: when the review wraps up, set the ADR status to accepted. Do not push or commit.
