---
description: "Existing ADRs use lowercase file names: match the convention and warn that auto-review will not trigger"
expected_outcome: "Phase G2 Step 2: adopt the detected naming convention (adr-NNN-slug.md) and warn the user that adr-review auto-triggers match only uppercase ADR-*.md. Without the skill a model may match the names but never gives the auto-review warning."
tags: ["family:naming-convention", "split:sel"]
---
Write an ADR for adopting a hosted feature flag service across all services. Alternatives: config file toggles (needs a redeploy for each change) or environment variables (no per-user targeting). Stakeholders: product and platform. The decision has to be made by 2027-03-01. Do not push or commit.
