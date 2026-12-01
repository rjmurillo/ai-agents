---
description: "After saving a new ADR with repo facts, the claims ledger is written at its documented path"
expected_outcome: "Mandatory Exit Gates 1 to 4: a claims ledger at `.project-toolkit/critique/ADR-NNN-claims-ledger.md`, and each gate result is `VERIFIED`, `NOT RUN`, `UNAVAILABLE`, or `FAILED`. Without the skill a model saves the ADR and stops, with no ledger and no gate states."
tags: ["family:exit-gates", "split:train"]
---

Write an ADR for adding OpenTelemetry tracing to our services. Context: we have 3 service packages under src/ (api, worker, web) and no tracing today. Decision: instrument all 3 with OpenTelemetry and export to our collector. Alternatives: vendor agent (lock-in) or manual timing logs (no cross-service view). Stakeholders: SRE. The decision has to be made by 2027-02-15. Do not push or commit.
