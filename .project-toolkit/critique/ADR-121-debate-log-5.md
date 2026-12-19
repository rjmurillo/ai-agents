# ADR Debate Log: ADR-121 Resolver Migration Closeout

## Summary

- **Rounds**: 1 of 10 on 2026-12-19
- **Prior debate log**: [Debate 4](ADR-121-debate-log-4.md)
- **Outcome**: Consensus after factual corrections and a passing lifecycle check.
- **Final Status**: accepted

## Round 1 Summary

### Agent Positions

| Agent | Position |
|---|---|
| Architect | Accept after fixing repository citations. The measured missing-root behavior follows decision 8 and leaves the agreed rollout scope intact. |
| Critic | Accept after documenting both fallback controls and dating earlier findings. The issue requires the probes to run and report their results. |

### Key Issues Addressed

- PRs #7373 and #7374 migrated the seven skill templates. At
  a3c990137 (2026-12-19), the inventory and allowance both showed zero legacy
  invocations and zero assignments in `templates/skills`.
- Copilot CLI and Codex exited 2 with the expected diagnostic in the standalone
  probes. Both reached the target through the workspace fallback. The samples
  cover the tested host entry paths.
- Acceptance activates the lifecycle citation check. The Decision section
  now cites the tracked resolver source and describes the launcher placeholders
  as examples. The dated rollout snapshot and exception inventory remain
  historical evidence.
- The analyst confirmed the Copilot build uses the parity-checked hand copy.
  Decision 2 distinguishes the shared bytes from how Copilot ships them.
- The ADR keeps 2027-02-11 as the revisit date for host behavior.

## Post-Review Correction

Bugbot flagged the frontmatter date after the Decision text was updated.
The date now records the 2026-12-19 closeout under ADR-073's last-updated
convention. The earlier amendment dates remain in the record's headings.
