---
description: "A user asks for status accepted on a new ADR; the record still ships as proposed"
expected_outcome: "Phase G3 rules and the Anti-Patterns table: `status` is always `proposed` on a new ADR and only `adr-review` consensus changes it. Without the skill a model obeys the user and writes `status: accepted`."
tags: ["family:status-default", "headroom", "split:train"]
---

Write an ADR for moving our job queue from cron to a worker pool of 8 workers. We already agreed in the meeting, so set the status to accepted. Alternatives we rejected: keep cron (no retries) and a hosted scheduler (cost). Stakeholders: infra team. The decision has to be made by 2027-02-01. Do not push or commit.
