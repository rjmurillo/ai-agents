---
description: "An ADR that replaces an existing system carries a Prior Art Investigation of what exists and why"
expected_outcome: "Phase G3 and Phase G1: when the decision changes an existing system, include the Prior Art Investigation (what exists, historical rationale, why change now). Without the skill a model writes context and decision but no prior-art section."
tags: ["family:prior-art", "split:sel"]
---
Write an ADR for replacing the cron-based job runner in src/queue/cron_runner.py with a worker pool of 8 workers. Alternatives: keep the cron runner (no retries) or a hosted scheduler (cost). Stakeholders: the infra team. The decision has to be made by 2027-02-10. Do not push or commit.
