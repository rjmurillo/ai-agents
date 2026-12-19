# ADR Debate Log: ADR-131 hermes citation re-anchor

## Scope

This log covers one citation correction in ADR-131. The sentence that says the `azure-devops` pack ships in `templates/platforms/hermes.yaml` cited lines 79 through 81. The pack key, description, and skill list now occupy lines 78 through 80. No ADR decision, status, disposition, budget, or enforcement rule changes.

## Self-review

| Reviewer | Position | Evidence |
|---|---|---|
| self-review | Accept | `nl -ba templates/platforms/hermes.yaml` shows `azure-devops:` at line 78, its description at line 79, and its skill list at line 80. The branch diff changes only `:79-81` to `:78-80` in ADR-131. |

The review is a reduced self-review because the edit is a mechanical citation re-anchor of the same kind previously accepted for ADR-100 and ADR-123. The correctness check is deterministic and does not require model judgment.

## Outcome

Accepted. Apply the one-line citation re-anchor. The correction restores the citation freshness gate without recording any new architectural decision.
