---
id: ADR-136
status: accepted
date: 2027-01-02
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: false
review-by: null
---

# ADR-136: The Kind of Edit Decides Who Approves a Governance Change

## Status

Accepted on 2027-01-02. All six seats of the review panel voted to accept. This record
lowers a review requirement, so it needed unanimous consensus
(`.claude/rules/governance.md`, MUST NOT 1). The votes are in the
[debate log](../critique/ADR-136-ADR-101-governance-approval-debate-log.md).

## Context

MUST 1 of `.claude/rules/governance.md` asks a human maintainer to approve every
change under `.agents/governance/`. It makes no difference between a new rule and
a moved line number.

The folder holds two kinds of text. One kind binds: rules, exceptions, owners,
and dates. The other kind records: tables and notes that point at code by path
and line, or say what the code does now. The second kind must change when the
code changes. A perf change that moves a function also moves the line that
`FAIL-OPEN-INVENTORY.md` cites for it.

We read the diffs of all 40 commits that changed the folder from 2026-12-03 to
2027-01-02 (`main` at `d5d09c0eca`, 2027-01-02):

| Measure | Commits of 40, at `d5d09c0eca` (2027-01-02) |
|---|---|
| Only a reference or a description of current behavior changed | 11 |
| A rule, exception, owner, or date changed, or the kind was in doubt | 29 |
| Of those 29, only entries of `agent-source-divergence.json` changed | 7 |

Of the 11, 8 changed only `FAIL-OPEN-INVENTORY.md`.

The pull requests also show that the rule leaves no record. None of the 40 has an
approving review from a person (GitHub, read 2027-01-02). Two have one from a
review bot. An approval given in another channel does not show there, so this does
not prove that nobody approved.

So the rule has two faults. It asks a person to read edits that carry no decision.
It also does not say what an approval is, so nobody can check later that one was
given.

On 2027-01-02 the maintainer decided to split the approval. Their own message is short: it
orders the split and names no kind of edit (message
`26b6b2a2-2e18-4a85-9cac-9af5e7eca25b`, in the thread of the
[factory supervisor](../factory/threads.md)). It answers an offer of the supervisor, an
agent, from 15:31:08Z of that day in the same thread (message
`msg_011Cidq724vDai2G5P5MCfiy`). The offer has the kinds: the maintainer approves changes
to rules, exceptions, owners, and dates, and June or the factory judge
([who they are](../factory/protocol.md#lights-out-escalation)) approves edits that "only
update line references or describe current behavior".

This record differs from the offer in two points:

- It counts a path that points at the same content in its new place as a record edit,
  because it describes where the content is now. The offer names line references only.
- The offer calls #8702 and #8710 examples of record edits. Each changed words in a
  `Target`, so under this record both belong to the maintainer.

This record writes the decision down and gives each side a test.

## Decision

The kind of edit decides who approves a change under `.agents/governance/**`. The
file name does not.

1. **A human maintainer approves** each rule, exception, owner, or date that a
   change adds, changes, or removes. A date here is an expiry, a review date, or a due
   date, not the day of a measurement. That includes:
   - a `Target`, and an inventory row added or removed, because a row has an owner
     and a date;
   - an edit in any column after which a row excuses other or more code, cases, or
     people, or blocks or shows less than before. This holds when the new text
     describes the code truthfully, and when a program or case is replaced and not
     added;
   - text that a program or an agent must follow, also when it is worded as a
     description, and a path that sets what a rule or an exception covers;
   - a marker that exempts text from a check, and its reason;
   - each entry of an allowlist, an exception file, or `model-pin-evidence.json`;
   - each entry and each digest in `agent-source-divergence.json`;
   - each change to `drift-allowlist.json`, `promotion-exceptions.json`, or
     `promotion-applicability.json`, which `.github/CODEOWNERS` gives an owner.

   This approval covers the edit of the file only. It does not accept an exception that
   decision 7 of [ADR-113](ADR-113-promotion-gate-evidence-and-exceptions.md) refuses.
2. **June or the factory judge approves a record edit.** A record edit only points a
   line or path reference at the same content in its new place, or describes current
   behavior. The test: after the edit, each rule, exception, owner, and date says what it
   said before and covers what it covered before. A reference to different content is not
   a record edit. In `FAIL-OPEN-INVENTORY.md`, a moved line reference is a record edit in
   each column, also in `Target`. A changed word in `Target`, `Owner`, or `Expiry` is not.
   For the other columns, the test decides.
3. **Both kinds in one pull request, or doubt about the kind, goes to the
   maintainer.** The approver reads the kind from the diff. A pull request text that
   calls the edit a record edit is a claim, not evidence.
4. **The maintainer's approval is a message they typed in T3** that approves the
   change and names the pull request or the exact change. It covers the governance edits
   that it names, or that the pull request held when they sent it, and never more than
   the request showed them. A short reply counts when it clearly answers one request that
   names the pull request and shows the exact change, and the pull request then names both
   messages. A later change to a rule, exception, owner,
   or date needs a new message. Whoever rules on the merge reads the message at its
   source, and the pull request names its ID and date. An agent's report of it, a commit,
   or any text on GitHub does not count, because agents use the same account there. The
   author asks the maintainer once for each version, in plain words, with the exact change. No ruling by June or the judge replaces it, and
   the texts that send human approvals to June, such as `protocol.md`, do not apply to it.
5. **June's approval of a record edit has the fixed line**
   `Governance edit: record only` under her ruling. Without the line her ruling does
   not cover the governance part of the pull request.
6. **Everything else in the rule stays.** Auto-merge stays prohibited for these
   files. MUST 2 to 5 (an ADR for significant changes, consensus for rules across
   roles, evidence, no change by one agent alone) and both MUST NOT items apply to
   each kind of edit as before.

## Prior Art Investigation

### What Currently Exists

- **Rule being changed**: MUST 1, "Changes MUST be reviewed and approved by a human
  maintainer. Auto-merge is prohibited for governance files."
- **When introduced**: 2026-04-26, commit `352d387adc` (#1733), with the first set of
  path-scoped rules. `9a9b3049e9` (#1788) moved it to `.claude/rules/` the same day.
- **Who checks it**: no program. None reads MUST 1, and the ruleset of `main` does not
  require a code owner review (read 2027-01-02). By
  rule 1 of [ADR-101](ADR-101-enforcement-planes.md), a check that the actor owns may
  advise and may not be the only thing before the trunk. MUST 1 is not even a check.

### Historical Rationale

These files bind every agent role, so an agent that changes them changes its own
limits. ADR-101 (section "Impact on Dependent Components") keeps MUST 1 "exactly as it
is" if only its Phases 0 and 1 ship, and retires it in Phase 3 at the earliest. This
record does not retire MUST 1. It departs from that row for record edits only, on the
maintainer's decision of 2027-01-02, and it is the unanimous ADR that
`governance.md` MUST NOT 1 asks for.

### Why Change Now

- **Has the original problem changed?** No. An agent must still not change its own
  limits, and Decision 1 keeps that with a person.
- **Is there a better solution now?** Yes. Since 2027-01-02 (`d5d09c0eca`, #8734) a
  factory judge that did not write the change rules on merge approvals, and June is the
  fallback. That reader did not exist in April 2026.
- **What are the risks of change?** An approver can take a rule change for a record
  edit. Decision 3 sends doubt to the maintainer, and the judge's proof set gets
  cases for that mistake.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|---|---|---|---|
| The maintainer approves every change | One sentence, no judgment about the kind | For 11 of 40 commits at `d5d09c0eca` (2027-01-02) the rule names a person who has nothing to decide | It spends the maintainer's attention on line numbers, and attention is what a real rule change needs |
| June or the judge approves every change | No wait for a person | Agents then approve changes to their own limits | The maintainer declined it: rules, exceptions, owners, and dates stay with them |
| Split by file name | A program can check it | Of the 19 commits that changed `FAIL-OPEN-INVENTORY.md` at `d5d09c0eca` (2027-01-02), 11 need the maintainer and 8 do not | The same file holds both kinds, so the name gives the wrong answer in both directions |
| Move the record tables out of `.agents/governance/` | The old rule then fits the folder | Each table also holds owners and dates, and validators and ADRs read the paths | It moves the question to another folder and does not answer it |
| A program decides: only changed line numbers are a record edit | No judgment about the kind. It covers 7 of the 8 inventory commits on June's side at `d5d09c0eca` (2027-01-02) | It does not show that the new numbers are right, and each true description then goes to the maintainer | It is narrower than what the maintainer decided. A check for the judge can still use it as a hint |
| Cite function names, not line numbers | Fewer record edits at all | The tables must change first, and descriptions still need an approver | It can come later, and it does not replace the split |

### Trade-offs

A split needs judgment, and judgment can be wrong. We accept that for record edits
only. The worst error is a wider exception that passes as a description. In this record,
the classification that went to the panel had 4 of the 29 commits on the wrong side. One added a program to a row. So the test asks what a row covers,
not only what it says.

## Consequences

### Positive

- At the rate of the 40 commits, 11 of 40 (`d5d09c0eca`, 2027-01-02) no longer need the
  maintainer.
- The maintainer's approval has a defined form that a later reader can check.

### Negative

- 29 of 40 (`d5d09c0eca`, 2027-01-02) still need the maintainer. 7 of those change only
  entries of `agent-source-divergence.json`, and a person cannot judge a digest by eye.
- A mixed pull request waits for the maintainer as a whole. An author who wants the
  faster route must split it.
- No program enforces the split. A program can find the files, and the edits that
  change only line numbers. For each other edit a reader must tell the kind.
- An agent that writes a rule change as a "description" can try to pass the check.
  Decision 3 and the judge's cases are the defense.

### Neutral

- The count is one reader's classification. The list is in the claims ledger, so a
  second reader can repeat it.

## Impact on Dependent Components

| Component | Dependency Type | Required Update | Risk |
|---|---|---|---|
| `templates/rules/governance.md` and its generated copies | Direct | MUST 1 states the split | Medium |
| `docs/landing-workflow.md`, section Governance | Direct | Link the split, keep the auto-merge ban | Low |
| Skills `ai-agents-change-control`, `ai-agents-docs-of-record`, `ai-agents-research-methodology` | Direct | Replace "human approval" with the split | Low |
| `classify_change.py` in `ai-agents-change-control` | Direct | A class of its own for `.agents/governance/` names the split | Low |
| `.project-toolkit/factory/judge.md`, `protocol.md`, and `scripts/factory/factory_ruling.py` | Indirect | A separate change adds the split, the exception to the routes of `protocol.md` that lead to June, the fixed line of Decision 5, and proof cases | High |
| ADR-101, row for MUST 1 | Indirect | The row points to this record. Its Phase 3 still needs its own ADR | Low |

## Implementation Notes

- The rule, the skills, and the docs change together with this record.
- The judge's page and program change in their own pull request, because a change to
  the judge needs its own proof. Until that is on `main`, each judge approval of a
  record edit goes to the factory supervisor before the merge.
- **When to look again**: a merged record edit that turns out to have changed a rule,
  exception, owner, or date. The maintainer then decides if the split stays.
- **Rollback**: revert the commit. MUST 1 then asks the maintainer for every change
  again.

## References

- [ADR-101: Enforcement planes](ADR-101-enforcement-planes.md)
- [Claims ledger](../critique/ADR-136-claims-ledger.md)
- [Factory judge](../factory/judge.md)
- [Lights-out escalation](../factory/protocol.md#lights-out-escalation)
