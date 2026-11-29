# ADR-130 Claims Ledger

Each row is a factual claim in ADR-130, the command or source that checks it,
and the result. Probe rows cite runs made in the authoring session on
2026-11-28 with a scratch harness (`probe_reads.py`, stream-json counts of
Skill calls, rule reads, tool errors, and whether rule text reached the
transcript). The harness and its plugins lived outside the repository.

| # | Claim | Kind | Check | Result |
|---|---|---|---|---|
| 1 | Plugin docs: "To include instructions in a plugin, write them as a skill" | quote | code.claude.com/docs/en/plugins/components, saved copy line 244 | VERIFIED |
| 2 | Hook `additionalContext` capped at 10,000 characters; past it, file path plus 2,000 character preview | quote | hooks doc, saved copy lines 1098 and 1194 | VERIFIED |
| 3 | Rules load from project `.claude/rules/` and `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/rules/` only | behavior | memory doc plus probe: `$HOME/.claude/rules` ignored when `CLAUDE_CONFIG_DIR` set | VERIFIED |
| 4 | Pointer variant: read attempted 6/6, denied 6/6, cache path denied too | behavior | probe runs, Haiku and Sonnet | VERIFIED (session probe) |
| 5 | `allowed-tools` variant: Skill call denied 4/4 | behavior | probe runs | VERIFIED (session probe) |
| 6 | `@` attach delivered 0/2 | behavior | probe runs | VERIFIED (session probe) |
| 7 | Inline text delivered 4/4 | behavior | probe runs | VERIFIED (session probe) |
| 8 | `core` 7,167 B, `universal` 8,886 B, total 16,053 B at 86a9e3a0da | count | `wc -c templates/rules/core.md templates/rules/universal.md` | VERIFIED |
| 9 | 104 shipped skills; +core puts 28 over 24,576 B; +core+universal puts 82 over; 2 already over, at 00a53bf1d6 | count | size script over rendered shipped `SKILL.md` files | VERIFIED (session measurement) |
| 10 | Partial holds 2,985 B (2026-11-28, run 3 text) | count | `wc -c templates/skills/partials/always-on-preamble.mustache` | VERIFIED |
| 11 | Existing single-topic partials included by 1 to 9 skills at 86a9e3a0da | count | grep of `{{> name}}` across `templates/skills/*.tmpl` | VERIFIED (min 1, max 9 for `host-delegation`) |
| 12 | ADR-129 skill-body lift Sonnet +1.05, Opus +0.83 on 11 positive, 7 negative scenarios | quote | `evals/reports/rule-activation-always-on-core-2026-11-26.md` lines 192 to 200 | VERIFIED |
| 13 | ADR-129 asks the deciding record for byte ceiling, gate threshold, restatement test, render choice | quote | ADR-129 section "Direction, Not Decided" | VERIFIED |
| 14 | `npx init` copies the shipped (linked) rules into consumer `.claude/rules/`; package not on npm | behavior | `packages/ai-agents-cli/README.md:11`; `packages/ai-agents-cli/scripts/build-bundle.ts:102` and 105 copy only symlinked entries under `rules/`; `docs/installation.md:157` | VERIFIED (corrected after refuting seat: path, and copy is symlinked rules only) |
| 15 | No e2e test asserted rule loading | absence | grep `rules` in `tests/e2e/test_plugin_load_smoke.py` before this change | VERIFIED (scope: that file, the plugin load smoke test) |

## Gate results

- Refuting seat (analyst, Haiku): 1 finding, row 14 (wrong path; copy limited to symlinked rules). Corrected in row 14 and the ADR. Rows 8 and 10 rechecked with `wc -c`: 7,167, 8,886, 2,131 B (run 1 text). Row 10 re-measured at 2,985 B after run 3, 2026-11-28.
- Self-consistency: Decision 1 to 6 and Consequences compared. Decision 1 scopes shipped skills; Consequences name the no-skill session and agent gaps. No contradiction found.
