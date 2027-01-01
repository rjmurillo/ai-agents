# A Skill Description Must Work Cut At 70 Characters And In Full

**Category**: skill routing, first-principles contradiction
**Source**: 2026-12-31 session. Host Claude Code 2.1.358, targets
`claude-opus-5-6` and `claude-sonnet-5-6`.

## Question

When two skills could answer one request, is a closing `Do NOT use` clause enough to
send the request to the right one?

## Conventional answer

Yes. Each description is at most 200 characters, and the clause sits at the end.

## First-principles position

A clause routes only when the model can read it. What the model reads depends on how
many skills are installed, not only on the file.

## Evidence

Surprise: 194 of 234 entries (2026-12-31) were cut to 70 characters in a full session.

- The cut falls at the last whole word inside 70 characters. A closing clause is not
  in the listing at all.
- A rewrite that put the user's words first raised owner loads on close questions in
  the cut listing from 111 to 165 of 240 (2026-12-31).
- The same rewrite first dropped old trigger phrases. In the full listing, Sonnet fell
  from 110 to 95 of 134 older questions (2026-12-31). The phrases had to come back.

## Limits

One host version. One author wrote the questions and the edits.

## Decision

Put the user's words in the first 70 characters. Keep the trigger phrases and the
`Do NOT use` clause after them. Test a change in both listings. The runs are in
`evals/reports/skill-boundary-questions-2026-12-31.md`.
