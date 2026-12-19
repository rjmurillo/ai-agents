# ADR Debate Log 2: ADR-131 Amendment 2026-12-14, review fixes

## Summary

- **ADR**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`
- **Rounds**: 1 of 10
- **Outcome**: Consensus. Architect Disagree-and-Commit, critic Accept. The architect dissent named one sentence, and the edit then took the architect's replacement text for it.
- **Final Status**: unchanged (accepted record, amendment in place)
- **Panel**: reduced panel, architect and critic. The edit is prose only. It changes no executable enforcement and no rule that a gate reads.
- **Prior debate log**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-debate-log.md`, closed by consensus (6 of 6 Accept).
- **Claims ledger**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-claims-ledger.md` (row 20 and gate rows 1 and 4 relabeled in this edit)

## Why the edit exists

A `/review` run on the branch (round 1, 2026-12-14) returned record defects from three axes:

- `agent-safety`: the Status paragraph states owner acceptance of the record and then names Amendment 2026-12-14, with no statement that the amendment has no owner acceptance. Item 5 let `chars` or `state` change on a new `source` text. Item 10 did not name who reviews a ratchet raise. Ledger gate 4 read VERIFIED although 11 of 21 rows were not checkable by reading.
- `decision-rigor`: item 2 did not say where the gate value of 15,000 comes from. Ledger row 20 read VERIFIED for a claim the repository cannot show. Item 5 stated the same claim as a plain fact.
- `analyst`, `roadmap`, `code-quality`, `spec-compliance`: ledger gate 1 said 26 rows. The ledger has 36.

## Edit Scope

- Status: one sentence added. No owner acceptance of Amendment 2026-12-14 is on record; its review is the six-seat debate and this reduced-panel review.
- Amendment 2026-12-14 item 2: the gate value is the recorded budget of Decision 1, the target of spec criterion 3. The amendment did not choose it from the 14,915 to 15,063 range of item 6.
- Item 5: the no-probe statement is now the author's statement, and the record cites no session record for it. A probe result needs a dated amendment that cites the probe artifact. `chars` and `state` change only that way.
- Item 10: a fold or a shorten under the ratchet follows the Decision 2 rules. The Decision 1 ratchet rule gives the ratchet to the PR reviewer, who accepts or rejects the reason. The loader refuses a value above the host budget. A `gate_roots` change is a change to the gate of items 1 and 4.
- Claims ledger: row 20 is SELF-REPORTED. Gate 1 reads "VERIFIED for 34 of 36 rows". Gate 4 reads "PARTIAL: read-only check of 10 rows; NOT RUN for the other 26".

## Round 1 Summary

### Agent Positions, Phase 1

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes | Two P1: the item 5 clause "the repository holds no session record" was an absence claim with no stated search; the item 10 clause that the agent who writes a raise does not accept its reason added policy that Decision 1 does not state. Two P2: an actor rule in item 5, and an unreadable source ("as the brief directed") in item 2. Decision 1 line 64 and Decision 2 item 1 are cited accurately. |
| critic | Accept with fixes | Two P1: item 5 let an agent write the amendment and then change `chars`; item 10 did not bind who the PR reviewer is. Five P2: Status did not name the later review; item 2 cited the unreadable brief; item 5 absence claim; item 10 covered `gate_roots` with a rule that item 5 does not state and held a number that can go stale; ledger gate 4 still overstated its evidence. |

### Fixes applied

1. Item 5: "this record cites no session record that shows it" (architect P1, critic P2).
2. Item 5: "The probe is an owner decision, so no agent starts that change alone" replaces the bare actor rule. The owner gate is the probe decision that the same item already states (critic P1, architect P2).
3. Item 10: "That rule gives the ratchet to the PR reviewer, who accepts or rejects the reason" (architect P1).
4. Item 2: the source is Decision 1 and spec criterion 3, not the brief (both seats, P2).
5. Status: names both reviews (critic P2).
6. Item 10: "above the host budget (15,000)", and a separate sentence for `gate_roots` (critic P2).
7. Ledger gate 4: PARTIAL, with the row counts (critic P2).

### Agent Positions, Phase 4 convergence

| Agent | Vote | Note |
|---|---|---|
| architect | Disagree-and-Commit | Dissent: the sentence "`gate_roots` changes only with a dated amendment to this record" was new policy. The edit then took the architect's replacement: "a `gate_roots` change is a change to the gate of items 1 and 4". No other P0 or P1. |
| critic | Accept | No P0 or P1 left. It re-read items 5 and 10 only. |

### Conflict and resolution

The critic asked for "The PR reviewer is a person other than the author of the raise. An agent review does not accept the reason." The architect rated the author and acceptor split as policy that Decision 1 line 64 does not state. The edit does not add the sentence, because a prose-only edit adds no policy. The critic accepted the downgrade.

### Open P2 items, not changed

- Who qualifies as "the PR reviewer" of a ratchet raise. Decision 1 does not say, and an agent review could count. This is an owner decision.
- Whether a `gate_roots` change needs a dated amendment. The record now says only that it changes the gate.
- The open P2 list of the prior debate log stands.

## Recommendations

- The owner reads Amendment 2026-12-14 and records acceptance or a reversal in the Status paragraph.
- The owner decides the two open P2 items above when the ratchet rule next changes.
