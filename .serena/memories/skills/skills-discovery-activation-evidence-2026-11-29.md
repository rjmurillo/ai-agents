# Skill discovery and activation: what was measured and what the owner said

Recorded 2026-11-29 at tree `df26bfb752`. Evidence only. The requirements and options live in
`.project-toolkit/specs/PRD-skill-discovery-and-activation.md` and its two child PRDs.

## What the owner established

Richard Murillo stated these between 2026-11-25 and 2026-11-28. They hold across designs.

- Natural language is the interface. A design that needed a typed skill name was rejected on 2026-11-28.
- Voice dictation into the prompt window counts. Transcribed text has no slashes and can mangle names.
- One sentence can call for several independent skills, for example a workflow skill plus an autonomy mode.
- A user does not have to know internal skill names.
- Each host stays under its listing budget, effectiveness is measured, and evals gate description changes and cuts.
- Two structure directions were left open: fold most skills into lifecycle skills, or keep skills separate
  with gstack-style compact entries.
- Which skills ship to Copilot, and any host budget raise, are the owner's calls.

The rejected design hid most skills behind a few visible entry skills. The owner's three objections: hidden
skills need a typed name, a user cannot name several skills in one request, and dictation cannot produce the
syntax.

## Measured facts

- Shipped Copilot tree at `df26bfb752` (2026-11-29): 103 skills, 31,364 description chars, 42,419 listing
  chars at 93 chars of markup per entry. In the name-order model 36 skills keep a description at 15,000.
- Shipped Claude tree at `df26bfb752` (2026-11-29): 104 skills, 31,660 description chars, 33,669 listing
  chars with bare names.
- Copilot entry markup varies with the location word: `user` 4 chars, `plugin` 6, `project` 7 (2026-11-29).
  Counting with or without the trailing newline moves the largest observed full-entry total between 14,915
  and 14,943. Both sit under 15,000.
- The Copilot budget is shared. Last 400 parsed sessions on the owner's machine (2026-11-29): 6,819 `user`
  entries, 2,071 `project`, 253 `plugin`.
- Claude Code 2.1.332 (bundle read 2026-11-28): budget is env `SLASH_COMMAND_TOOL_CHAR_BUDGET`, else
  `floor(contextWindow * 4 * 0.01)`, or a server flag. Observed live: 334 skills, 133,113 chars against a
  30,000 budget (2026-11-28). Over budget, skills rank by a usage score with a 7-day half-life.
- Host hooks, from docs (2026-11-28): Claude Code `UserPromptSubmit` can add context on each prompt. Copilot
  config-file prompt-submit output is dropped; `sessionStart` can add context.
- Routing eval of record (2026-11-26): 340 single-skill queries, stub bodies, cap lifted to 80,000. Correct
  rate 0.947 and 0.962 after the description diet. Only the full-visibility result files are committed.

## The open conflict

Routing is about 0.95 with every description shown. A separate session on 2026-11-28 reported a skill
activating on 1 of 45 agent tasks with 67 of 104 descriptions visible and 2 of 45 with all 104 visible. That
run has no committed record as of 2026-11-29, and nobody labeled whether those tasks needed a skill. Until
they are labeled, "fit the budget" and "skills activate" stay separate questions.

## Arithmetic worth keeping

At 15,000 chars with 93 markup and a 15-char name: 13 entries leave 1,045 chars each, 30 leave 392, 70 leave
about 107. Showing all 103 Copilot skills needs a mean description near 38 chars against 304.5 today
(`df26bfb752`, 2026-11-29). A 260-byte entry costs 353 chars on Copilot, so 42 fit.
