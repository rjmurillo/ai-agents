# ADR Debate Log 2: ADR-130 Plugin Skills Carry a Condensed Always-On Preamble

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-130-debate-log.md`
- **Outcome**: Consensus (2 of 2 Disagree-and-Commit)
- **Final Status**: proposed

Reduced panel (architect, critic): the edit is prose scope, and the
enforcing test changed only by an exclusion list.

## Round 1 Summary

### Key Issues Addressed

The pre-PR `Skill Rewrite Evidence (ADR-127)` gate failed: 18 skills moved
sections into `references/`, which ADR-127 decision 7 gates on eval receipts.
Without the moves, 10 skills exceed `skill_size.py` and all six
instruction-bytes fixtures exceed their ceilings. The record now defers those
19 skills (`review` included, whose move went to `resources/`) to a follow-up
that carries the evidence.

| Finding | Raised by | Priority | Disposition |
|---|---|---|---|
| Decision 1 title and text still say every shipped skill | architect, critic | P1 | Fixed |
| Measurement SHA named a state that holds the moves | architect | P1 | Fixed: base 8aa56df21e plus include, with commands |
| Follow-up has no tracking point | architect, critic | P1 | Fixed: #7885 stays open until the list is empty |
| Reach test claim and positive consequence omit the deferral | critic | P1 | Fixed |
| `autoplan` is the default router, so the gap is wider than stated | critic | P1 | Fixed in Consequences |
| Other "every shipped skill" lines; stale rollback clause; README pointer | critic | P2 | Fixed |
| Deferred list can grow silently | architect | P2 | Fixed: test caps it at 19 |

### Agent Positions

| Agent | Position |
|---|---|
| architect | Disagree-and-Commit: the entry skills still carry no rules |
| critic | Disagree-and-Commit: text contradictions, all one-line fixes |

## Dissent Recorded

- The five lifecycle skills and `autoplan` get no rules until the follow-up.
