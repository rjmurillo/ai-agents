# Claims Ledger: ADR-131 Amendment 2026-12-08, context fold split

Scope: the two rows that replace the `context-gather`, `context-optimizer`, `context-hub-setup` row in the Amendment 2026-12-08 table of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. Checked in the working tree on branch `refactor/fold-context-into-research` at `f76296268` (2026-12-08).

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| 1 | Report `evals/reports/context-fold-routing-2026-12-08.md` exists | path | `test -f` | VERIFIED |
| 2 | Folded first set 24 of 24 after against 24 of 24 before | count | count `first` against `skill` (after) or `before_skill` (before) for the 6 rows with `before_skill`, over the 4 `.jsonl` files in `evals/reports/context-fold-routing-2026-12-08/` | VERIFIED: 6 of 6 in each arm in each of 4 files |
| 3 | Held-out 38 of 40 after against 36 of 40 before | count | same count over `held-out/*.jsonl` | VERIFIED: before 9 of 10 in each file; after 10, 10, 9, 9 (sonnet default, sonnet 80000, opus default, opus 80000) |
| 4 | The held-out writer was a separate subagent that saw only the pre-fold descriptions | behavior | session record: sonnet `Agent` call whose prompt held only the two old descriptions; compare `held-out/writer-raw.json` with `held-out/queries.json` | VERIFIED: 10 of 10 query texts match |
| 5 | Models sonnet and opus 5.5, default cap and 80000 | count | `model` and `char_budget` fields over all rows | VERIFIED: 232 rows, 0 errors, `served` equals `model` |
| 6 | No tuning round ran | behavior | the `research` description in `arms.json` after arm equals the description committed in `55aee97cb` | VERIFIED: arms rebuild at `5bd931a9e` equals `arms.json` |
| 7 | Own `research` rows fell from 10 of 12 to 7 of 12; sonnet picked `claude-api` or `analyze` | count | Counter of `first` per arm for `research:verbatim`, `research:close`, `research:paraphrase` | VERIFIED: in the order verbatim, close, paraphrase, before 2+4+4, after 2+3+2; after misses `claude-api` 2, `analyze` 1, none 2 |
| 8 | Estimated saving 537 | count | 93 + len(name) + len(description) for the two removed entries in the before arm | VERIFIED: 264 + 273 |
| 9 | Measured 548; `src/copilot-cli/skills` 22,322 at `e38367164` to 21,774 | count | `git show e38367164:scripts/skill_description_budget.json`; `scripts/skill_description_budget.py` on the branch after merging `e38367164` | VERIFIED: ceiling 22,322 at main; listing 21,774 on branch. Also 548 against `d562b4799` before that merge (23,133 to 22,585) |
| 10 | `research` description 5 chars shorter, `context-optimizer` 6 chars shorter | count | description lengths in both arms | VERIFIED: research 180 to 175; context-optimizer 199 to 193 |
| 11 | Notice line in `docs/training/install-on-every-host.md` | quote | `grep -n "Notice: \`context-gather\`"` | VERIFIED: line 409 |
| 12 | First attempt failed: held-out 20 of 24 against 23 of 24; misses went to `memory-search` or made no `Skill` call | quote | read `evals/reports/context-fold-routing-2026-12-08/first-attempt/report.md`, Formal result | VERIFIED |
| 13 | `skillforge` and `prompt-engineer` descriptions keep pointers at `context-optimizer` | quote | `grep -n "context-optimizer" templates/skills/skillforge.SKILL.md.tmpl templates/skills/prompt-engineer.SKILL.md.tmpl` on the branch; both files equal `origin/main` | VERIFIED |
| 14 | Removal checklist run | behavior | `build_all.py --check`, orphan-ref scan | VERIFIED at `b90504996` (after merging `e38367164`): `build_all.py --check` exit 0; `python3 .claude/skills/orphan-ref-validator/scripts/scan.py`, `Data.findings`: 63 on the branch and 63 on `e38367164`, the same (kind, file, name) multiset (41 distinct keys), none naming `context-gather` or `context-hub-setup` |
| 15 | The orchestrator's `context-gather` line is gated | behavior | read `scripts/validation/check_skill_rewrite_evidence.py:351`; `ls evals/agents/orchestrator/` | VERIFIED: an agent is ungated only when its case tree is absent; `evals/agents/orchestrator/` exists |
