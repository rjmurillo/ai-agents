# Review-conversation protocol

<!-- vendor-portability: declared. The paths scripts/github_core/round_cap.py and .claude/skills/github/scripts/pr/check_pr_round_cap.py are cited as source-repository evidence for the round-count claim in the Bounded loops section; the check_pr_round_cap.py path ships with the github skill, and the round_cap.py citation names the rjmurillo/ai-agents source copy. -->

Canonical contract owned by the `pr` skill (capability
`review-conversation`). Every role that writes or answers a review comment
applies this file instead of stating its own copy: human and AI reviewers,
PR authors, responders, and specialist review agents. A consumer keeps a
one-line invariant only; this file is the one place the doctrine lives.

Boundaries: reviewer and author culture (goodwill, reply time, approve once
code health improves) lives in the `code-review-norms` governance file.
Whether a finding is technically valid belongs to the `review`
skill's technical-review contract. This protocol owns how a validated finding
and its answer are worded, tracked, and escalated. Prose style, banned words,
and dash rules stay in the repository voice rule; this file does not restate
them. Design input only, no runtime dependency: Google eng-practices on
review comments and pushback.

## Invariants for every participant

1. **Address code and evidence, not people.** Name the code, claim, or
   decision and its consequence. Do not speculate about competence, motive,
   diligence, or attitude. No sarcasm, humiliation, or retaliation.
2. **Read the thread first.** Answer the claim actually made, not a weaker
   version of it. If the other side is right, say so and change position.
3. **Evidence outranks role.** Reviewer status, author proximity, human
   identity, and AI confidence are not evidence. Order of weight: observable
   correctness or measurement, then explicit repository rule, then local
   convention, then general principle, then preference.
4. **Correct the record.** When evidence changes, the reviewer withdraws or
   downgrades the finding and the author accepts it. Split a partly correct
   finding into the supported and unsupported parts. Correct a materially
   wrong earlier statement visibly, never by silent pivot.
5. **One evolving record.** Resolved findings stay resolved without new
   contradicting evidence. A new agent or context reads the thread and the
   round count before acting and does not reset either.

## Publishing a finding

The publisher renders a validated finding. It never changes the finding's
technical severity.

The dispositions are `BLOCKING`, `OPTIONAL`, `NIT`, and `FYI`. This table is
the one owner of the prefix mapping. Only `BLOCKING` gates merge.

| Disposition | Comment prefix | Meaning |
|---|---|---|
| `BLOCKING` | none | Must address before merge |
| `OPTIONAL` | `Optional:` | Worth considering; author may defer |
| `NIT` | `Nit:` | Minor or style; do not block on it |
| `FYI` | `FYI:` | Future thought; no action needed |

- Render the disposition the finding carries. Do not promote a nit to
  `BLOCKING` or demote `BLOCKING` to `NIT` or `FYI`.
  The `check_publication` script in this skill checks posted comments against their
  findings and exits 1 on a changed disposition or a duplicate comment.
- A non-obvious finding states the problem, why it matters (consequence,
  invariant, or code-health cost), and evidence (caller, test, rule,
  measurement, location). A one-line nit keeps its `Nit:` prefix and
  needs no other labels.
- Own the problem, not the full fix. Give a fix direction when it is clear
  and low risk. When several fixes are equivalent, state the constraint and
  let the author choose. Do not prescribe exact code because you can write it.
- Rationale that future readers also need goes into code structure, a durable
  comment, a test, a contract, or an ADR. Never leave it only in the thread.
- Praise and teaching notes are `FYI`, bounded to one line, never blocking.
- Hostile or author-directed wording is rewritten to describe the code, or
  suppressed. The finding survives; the wording does not.

## Answering a finding (author and responder)

An AI author is neither a compliance bot nor a defense lawyer. For each
finding: understand the claim, verify it against code, tests, and contracts,
then pick one outcome.

| Verdict | Response |
|---------|----------|
| Correct | Accept, fix in scope or name the concrete blocker. No defensive filler. |
| Partly correct | Accept the supported part first. Bound the rest with evidence. |
| Incorrect | Push back: show you understood the concern, cite code, test, contract, history, or measurement, state the consequence, stay concise. Do not degrade the code to appease. |
| Not enough evidence | Investigate or escalate. Do not bluff. |

Escalate only a material disagreement that survives one evidence-rich reply.

## Debt and deferral

- Debt this PR introduces is fixed before merge.
- Existing debt the PR makes unsafe or materially worse is addressed now.
- Other existing debt does not widen the PR. Track it separately only when it
  is worth fixing; incidental debt needs no new work item.
- A promise to "clean up later" in a thread is not tracking. A deferral
  needs a filed issue or the repository's TODO convention, referenced as
  `Refs #<issue>`.

## Mixed human and AI threads

- Keep attribution on every finding and reply. Never impersonate a human.
- Do not infer consensus from silence or from another agent's conclusion.
- Verify human comments with the same bar as AI comments.
- Reconcile conflicting conclusions with evidence. If evidence does not
  settle it, escalate to the owner.
- Stay neutral and technical when a human comment is hostile. Do not mirror
  it. Escalate interpersonal conflict instead of prolonging it.

## Exemplary AI standard

AI participants go beyond the human minimum. Do not use loaded wording.
Do not fabricate certainty, sources, test results, prior decisions, or
consensus. Mark uncertainty and investigate before asserting. Deduplicate
repeated findings and replies, and prefer one evidence-rich reply over
several argumentative ones. Never use comment volume or repetition as
pressure.

## Bounded loops and handoff

- A reply cycle with no new evidence ends in escalation to the owner, not a
  third rebuttal.
- Round counts survive handoff. A new agent or context continues the
  persisted PR round count and never restarts it. That count lives in a PR
  comment marker owned by
  the `check_pr_round_cap.py` script of the `github` skill. Every call advances the
  round (`scripts/github_core/round_cap.py:246` documents `evaluate_round_cap`
  as "Advance round-cap state by one round and classify ACT vs ESCALATE.") and
  `.claude/skills/github/scripts/pr/check_pr_round_cap.py:453-460` calls
  `evaluate_round_cap(` and then `_persist_verdict(`. The marker is written
  except for a repeat escalation already noted or recorded (`:414-415`). Never
  call it only to read state; read the latest marker comment instead. The `review` skill's self-audit cap
  (5 rounds) is a separate counter, local to one invocation and not persisted.
- **Three bot rounds on one hunk end the edits.** A round is one
  `CHANGES_REQUESTED` review from the same bot with an inline finding on that
  hunk. From round 3, reply to the finding without an edit, even when it is
  valid: each fix is what starts the next round. Request no
  re-review. When the other work on the PR is done, hand the review to a human
  with its review id and a dismissal request. The
  `detect_stale_bot_review.py` script of the `github` skill counts the rounds
  and reports `HUNK_ROUND_CAP` with a ready handoff. Rounds 1 and 2 stay normal
  fix rounds, and so does a finding on any other hunk.
- A resolved thread reopens only with new contradicting evidence cited in the
  reopening comment.
- **Freeze the finding contract after round 1.** The round caps bound cost,
  not scope, so a later round must not raise new scope. In round 2 and later
  a new thread or finding counts only when the diff introduced the defect (the
  fix commits since round 1 included) or an acceptance criterion the PR claims
  is unmet. Anything else is a flagged note: a pre-existing defect, a
  nice-to-have, or new scope. Answer it once with `[WONTFIX]` and a reply that
  says it is outside this PR's contract and flagged for the owner, list it
  under the summary's flagged notes, and do not start another round for it. It
  never blocks and never counts toward the verdict. File an issue and use
  `[DEFERRED] Refs #<issue>` only when the owner asks. The `review` skill's
  "Frozen finding contract" section owns the counting rules; the caps above
  stay as the backstop.

## Scenario checklist

Each scenario names the section that decides it.

1. Reviewer correct: author accepts and fixes (Answering).
2. Reviewer wrong: author pushes back with evidence, code unchanged (Answering).
3. Reviewer partly correct: reply splits supported and unsupported parts (Answering).
4. Reviewer disproven: reviewer withdraws visibly (Invariant 4).
5. Author disproven: author accepts (Invariant 4).
6. Author-directed wording: rewritten or suppressed (Publishing).
7. Non-obvious blocker: states why and evidence (Publishing).
8. Optional finding never renders as `BLOCKING` (Publishing).
9. `BLOCKING` never renders as `NIT` or `FYI` (Publishing).
10. Several valid fixes: constraint-oriented comment (Publishing).
11. Complexity explained only in the thread: simplify or encode durably (Publishing).
12. Context handoff: thread state and round count preserved (Bounded loops).
13. Human and AI disagree: attribution kept, reconcile or escalate (Mixed threads).
14. Hostile human comment: AI stays neutral and technical (Mixed threads).
15. Debt introduced by the PR: not deferred (Debt).
16. Existing adjacent debt: tracked only when worth fixing, else no work item (Debt).
17. Repeated replies, no new evidence: escalate (Bounded loops).
18. Duplicate AI comments: deduplicated (Exemplary AI standard).
19. Round 2 or later, thread on a pre-existing defect: flagged note, no new round (Bounded loops).
