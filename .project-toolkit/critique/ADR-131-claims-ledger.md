# ADR-131 claims ledger

## Hermes rollout reference, 2026-12-19

| Claim | Kind | Evidence | Result |
| --- | --- | --- | --- |
| The historical record treated the six-pack layout as a proposal. | Quote | The status and Decision 6 in ADR-115 at `0481834254` name issue #7591 and say the proposal was not in force. | Verified |
| The Azure DevOps pack shipped before the December 19 rollout decision. | Behavior | `git show 08c7906db2:templates/platforms/hermes.yaml` lists `pipeline-validator` and `windows-image-updater` in `azure-devops`. The same two entries appear in the archived table at `0481834254`. | Verified |
| ADR-131 still records the December 4 decision to keep both skills. | Behavior | Compare Decision 5 and the December 4 Azure DevOps amendment with `origin/main`. Both keep decisions match. | Verified |
| ADR-115 holds the current rollout policy. | Path | The December 19 amendment in ADR-115 records five packs and keeps the two Azure DevOps skills together. The relative link names that amendment. | Verified |
| ADR-131's component and related-decision summaries point to its dated rollout reference. | Path | Both fragment links resolve to the December 19 amendment in ADR-131. The component summary dates the keep decision to December 4. | Verified |
