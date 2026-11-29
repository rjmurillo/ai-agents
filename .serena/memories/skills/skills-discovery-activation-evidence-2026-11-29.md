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
- Two structure directions were open on 2026-11-28. On 2026-11-29 the owner endorsed suitable folds, the gstack pattern and load-time injection for Claude Code. Claude Code and Codex take priority, then Copilot. Engineering skills should fire on their own; all skills can also be user-invoked.
- Which skills ship to Copilot, and any host budget raise, are the owner's calls.

The rejected design hid most skills behind a few visible entry skills. The owner's three objections: hidden
skills need a typed name, a user cannot name several skills in one request, and dictation cannot produce the
syntax.

## Measured facts

- Shipped Copilot tree at `df26bfb752` (2026-11-29): 103 skills, 31,364 description chars, 42,419 listing
  chars at 93 chars of markup per entry. In the name-order model 36 skills keep a description at 15,000 (`df26bfb752`, 2026-11-29).
- Shipped Claude tree at `df26bfb752` (2026-11-29): 104 skills, 31,660 description chars, 33,669 listing
  chars with bare names.
- Copilot entry markup varies with the location word: `user` 4 chars, `plugin` 6, `project` 7 (2026-11-29).
  Counting with or without the trailing newline moves the largest observed full-entry total between 14,915 and 14,943 (2026-11-29). Both sit under 15,000.
- The Copilot budget is shared. Last 400 parsed sessions on the owner's machine (2026-11-29): 6,819 `user`
  entries, 2,071 `project`, 253 `plugin` (2026-11-29).
- Claude Code 2.1.332 (bundle read 2026-11-28): reported bundle reading: budget is env `SLASH_COMMAND_TOOL_CHAR_BUDGET`, else
  `floor(contextWindow * 4 * 0.01)`, or a server flag. Observed live: 334 skills, 133,113 chars against a
  30,000 budget (2026-11-28). Over budget, skills rank by a usage score with a 7-day half-life.
- Host hooks, from docs (2026-11-28): Claude Code `UserPromptSubmit` can add context on each prompt. Copilot
  config-file prompt-submit output is dropped; `sessionStart` can add context.
- Routing eval of record (2026-11-26): 340 single-skill queries, stub bodies, cap lifted to 80,000. Correct
  rate 0.947 and 0.962 after the description diet. Only the full-visibility result files are committed.

## The open conflict

The routing eval measures stub selection, not task activation. The evidence for #7914 at `2bec8b73e2` (2026-11-28) records zero Skill calls in 330 Sonnet-only toolkit runs. Earlier activation counts included another serving model. The paired 40-instance bare and shipped-toolkit arms both resolved 34 tasks, with median tokens per task 86,930 and 175,410 (2026-11-28). The owner bar in #7914 rejects parity at twice the cost.

PR #7912 records a 200-character cap for new or edited descriptions and a report-only Claude Code listing budget. At `b79eebd5f4` (2026-11-29), the measured entry-cost model yields 35,334 chars for the 104 shipped Claude skills. The plugin share is 20,863 chars after built-ins and margin. This supersedes the bare-name cost above for the shipped plugin.

## Arithmetic worth keeping

At 15,000 chars with 93 markup and a 15-char name: 13 entries leave 1,045 chars each, 30 leave 392, 70 leave
about 106.3. Showing all 103 Copilot skills needs a mean description near 38 chars against 304.5 (`df26bfb752`, 2026-11-29). A 260-byte entry costs 353 chars on Copilot, so 42 fit.
