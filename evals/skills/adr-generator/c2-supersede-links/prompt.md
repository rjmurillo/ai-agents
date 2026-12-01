---
description: "Superseding an ADR writes a new record with supersedes and sets superseded-by on the old one"
expected_outcome: "Amend Mode step 2: a superseding decision is a new ADR with `supersedes: [ADR-NNN]`, and `superseded-by` is set on the old record. Without the skill a model edits ADR-002 in place or leaves `superseded-by: null` on it."
tags: ["family:supersede", "headroom", "split:train"]
---

ADR-002 has workers poll the config store over REST. We now push config over gRPC streaming instead. Supersede ADR-002 with a new ADR. Alternatives: keep polling at 5 seconds (load) or use webhooks (needs inbound ports). Stakeholders: platform team. The decision has to be made by 2027-03-01. Do not push or commit.
