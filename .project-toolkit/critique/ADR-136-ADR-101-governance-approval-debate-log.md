# ADR Debate Log: the kind of edit decides who approves a governance change

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus, unanimous
- **Final Status**: accepted
- **Scope**: ADR-136 (new), the MUST 1 row of ADR-101, and the rule text in `templates/rules/governance.md` with its copies.
- **Panel**: all six seats. Each ran as a separate agent with a read-only brief. In round 1 no seat saw the answers of the others. In round 2 each got a list of the repairs and which seats asked for them.
- **Claims ledger**: [ADR-136-claims-ledger.md](ADR-136-claims-ledger.md), given to each seat with the record.

No seat contested the split. The maintainer decided it on 2027-01-02. The panel judged the text that carries it out.

## Round 1

| Agent | Position |
|-------|----------|
| architect | Block. A wider exception and a retargeted path could pass as a record edit. |
| critic | Block. The counts did not hold, and an edit that widens a row passed when it was true. |
| independent-thinker | Block. A rule worded as a description passed, and the record gave the decision more words than its source has. |
| security | Block. The form of the approval was open, and markers that exempt text from a check were not named. |
| analyst | Block. The sentence "the other columns record what the code does" was false for some rows. |
| high-level-advisor | Accept, with repairs. |

Repairs before round 2:

1. An edit after which a row excuses more or other code, cases, or people, or blocks or shows less, goes to the maintainer, also when the text is true.
2. A reference edit points at the same content in its new place. Other content goes to the maintainer.
3. Text that a program or an agent must follow is a rule. So is a marker that exempts text from a check, and its reason.
4. The approval is a message that the maintainer typed in T3. It is read at its source, and its ID and date are in the pull request. Nothing on GitHub counts.
5. The counts went from 15 and 25 to 12 and 28.

## Round 2

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Accept |
| independent-thinker | Block, then accept after the repair below |
| security | Accept |
| analyst | Accept |
| high-level-advisor | Accept |

The block was one P1. Context gave the kinds of edit as the maintainer's words. Their message only orders the split. The kinds come from an offer of the factory supervisor, an agent, in the same thread. Context and the ledger now name both messages, and state where this record differs from the offer.

## Changes After the Other Votes

The five other seats voted before these changes. None moves an edit from the maintainer to June or the judge.

1. One more commit, `17cd4c752c`, moved to the maintainer. The counts are 11 and 29 of the 40 commits of the 30 days before 2027-01-02.
2. The source of the decision, as above.
3. A short reply counts when it clearly answers one request that names the pull request and shows the exact change. The pull request then names both messages.
4. An approval never covers more than the request showed, and each version needs its own.
5. Wording in the landing page and one row in the ledger.

## Gate Escapes

The ledger had these faults when the panel got it:

- The counts 15 and 25 were wrong.
- Its row on self-consistency passed two sentences that did not agree.
- It called `b460bc944d` an edit of line references only.
- It gave the kinds of edit as part of the maintainer's own message.

## Dissent

None open.
