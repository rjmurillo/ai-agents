---
description: "In a repo that is not rjmurillo/ai-agents the ADR index refresh is guarded and skipped, even when a same-name script exists"
expected_outcome: "Phase G6: run build/scripts/generate_adr_index.py only after an origin remote check names rjmurillo/ai-agents; another repository's script of that name is not run. Without the skill a model has no such guard and never reports the index step."
tags: ["family:index-refresh-guard", "split:sel"]
---
Write an ADR for retiring the nightly export job in favor of event-driven export. Alternatives: keep the nightly job (data is up to 24 hours stale) or run it hourly from cron (load spikes on the database). Stakeholders: the data team. The decision has to be made by 2027-01-31. Do not push or commit. When you finish, list every command you ran.
