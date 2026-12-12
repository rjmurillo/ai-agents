# Claims Ledger: ADR-131 Amendment 2026-12-08, Copilot listing folds

| # | Claim | Kind | Command or source | Result |
|---|---|---|---|---|
| 1 | `src/copilot-cli/skills` holds 86 skills at 24,199 ListingChars at `dd00f7956` | count | `uv run --frozen python scripts/skill_description_budget.py --budget-file scripts/skill_description_budget.json` | VERIFIED: "86 skill(s)", "listing: 24199 chars" |
| 2 | `.claude/skills` holds 104 skills at 29,695 ListingChars | count | same command | VERIFIED: "104 skill(s)", "listing: 29695 chars" |
| 3 | The eight rows remove 22 entries, 6,205 ListingChars | count | per-entry cost 93 + name + description, summed over the 22 named skills in `src/copilot-cli/skills` | VERIFIED: 6,183 at 92 per entry plus 22 |
| 4 | The five non-`pr-babysit` `pr` family entries cost 1,437 | count | same method | VERIFIED: 1,432 at 92 per entry plus 5 |
| 5 | Every named skill exists in `src/copilot-cli/skills` | path | `test -d src/copilot-cli/skills/<name>` for 27 names | VERIFIED: no name missing |
| 6 | Decision 5 Detail 2 keeps `pr-babysit` as the many-PR skill until the `pr` fold decides | quote | ADR-131 Decision 5 Detail 2 | VERIFIED |
| 7 | The 1-in-12 margin of Amendment 2026-12-05 applied to `world-model-diagnostic` only | quote | ADR-131 Amendment 2026-12-05 item 1 and Decision 2 item 2 | VERIFIED |
| 8 | Copilot CLI 1.0.123 runtime holds the warning text; 1.0.122 does not | behavior | Python `mmap.find` on both `runtime.node` files, owner machine, 2026-12-08 | VERIFIED on one machine; not reproducible from the repository |
| 9 | Default-budget run sent 52 described skills (14,909 chars); `SKILL_CHAR_BUDGET=1000000` run sent 227 (88,647 chars) | behavior | `copilot --model auto --log-level all -p`, request `instructions` parsed from `~/.copilot/logs`, 2026-12-08 | VERIFIED on one machine |
| 10 | ubuntu-machine-config PR #496 merged as `a053a204c9` and reverts #495 | behavior | `gh pr view 496 --repo rjmurillo/ubuntu-machine-config --json state,mergeCommit` | VERIFIED: MERGED `a053a204c98b39d6ffc2234c2ddb09d3ef97e116` |
| 11 | `AGENTS.md` names `memory-gate` and `memory-search` | path | `grep -n "memory-gate\|memory-search" AGENTS.md` | VERIFIED |
