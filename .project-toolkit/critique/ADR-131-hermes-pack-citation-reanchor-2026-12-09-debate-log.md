# ADR Debate Log: re-anchor one ADR-131 citation after the context fold

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (proposed)
- **Scope**: one line-number citation in line 171 of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement and no rule another gate reads.

The edit changes `templates/platforms/hermes.yaml:80-82` to `templates/platforms/hermes.yaml:79-81`. It changes no decision, status, requirement, or enforcement rule.

## Evidence

Branch `refactor/fold-context-into-research` (PR #8085) folds `context-gather` and `context-hub-setup` into `research`. After the merge of main at `824ea71ee` (2026-12-09), the branch removes the line `context-gather, context-hub-setup,` from the Hermes `knowledge` pack list in `templates/platforms/hermes.yaml`. The lines below it move up by one.

- `templates/platforms/hermes.yaml:79` is `azure-devops:`, line 80 is its `description`, and line 81 is `skills: [pipeline-validator, windows-image-updater]`. Line 82 is a comment.
- The pre-push citation freshness gate (reverse pass) reported the old range: "none of the cited anchors ('azure-devops') appear at lines 80-82".

## Round 1 Summary

### Key Issues Addressed

- Whether lines 79-81 hold the `azure-devops` pack that the sentence describes. Both seats read them: they do.
- Whether another document cites a `hermes.yaml` line that the removal moved. The critic searched Markdown outside `src/`, scratch, and critique. The hits at ADR-131 line 99 (`:10`), `.project-toolkit/analysis/hermes-pack-jobs-to-be-done-2026-11-25.md` line 95 (`:21`), and `.project-toolkit/specs/SPEC-ship-driver.md` line 252 (`:55`) are above the removed line and did not move.
- Whether a citation-only edit fits the reduced panel. Both seats: yes.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accepted. No P0, P1, or P2 findings. |
| critic | Accepted. No P0, P1, or P2 findings. |

## Final Disposition

Consensus: accept the re-anchor. ADR status stays proposed.
