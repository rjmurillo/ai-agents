# ADR Debate Log: security-review fold, ADR-131 row with ADR-115 and ADR-041 repoints

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after fixes (6 of 6 Accept with fixes)
- **Final Status**: unchanged (ADR-131 accepted, ADR-115 accepted, ADR-041 accepted)
- **Scope**:
  - `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`: the `security-scan`, `threat-modeling`, `codeql-scan` row of the Amendment 2026-12-08 table.
  - `.project-toolkit/architecture/ADR-115-native-plugin-support-per-host.md`: lines 63 and 135, citation repoints after the fold.
  - `.project-toolkit/architecture/ADR-041-codeql-integration.md`: Amendment 2026-12-08 and item 1 of the 2026-11-09 amendment (guarded path), with `.project-toolkit/analysis/adr-041-review-caller-rules.md`.
  - The generated index `.project-toolkit/architecture/README.md`.
- **Panel**: full, six seats (architect, critic, security, analyst, independent-thinker, high-level-advisor). The ADR-041 edit documents the path of an executable guard (`codeql_scanner_guard.py`), so the reduced panel did not apply.
- **Prior debate logs**: `ADR-131-reflect-checkpoint-fold-2026-12-08-debate-log.md`, `ADR-041-debate-log-4.md`, all closed.

## Evidence

- `evals/reports/security-review-fold-routing-2026-12-08.md` and its folder; the critic re-ran `score_fold.py` and matched every number.
- `.project-toolkit/security/SR-security-review-fold-2026-12-08.md`, the security agent review (Decision 2 item 5).
- `scripts/skill_description_budget.py`: `src/copilot-cli/skills` 23,133 ListingChars at `efdcb043f` to 22,308 at `b9cf4b008`, a saving of 825.
- `src/claude/skills/review/scripts/codeql_scanner_guard.py`: `GUARDED_SCRIPT_DIR = "skills/security-review/scripts/codeql"`; `git ls-files` lists one tracked file there.

## Round 1 Summary

### Key Issues Addressed

- P0 (high-level-advisor, critic): the row said "Admitted ... on merge" while the ADR-127 agent rewrite evidence gate is red. The fold changes the rendered `security` agent, and the gate needs receipts under `evals/agent-rewrites/security/`, which no PR has landed. The row now says "Approved in direction 2026-12-08, not admitted" and names the gate, the receipt path, and draft PR #8009.
- P1 (architect, critic): the security verdict had no committed source. The review is now `.project-toolkit/security/SR-security-review-fold-2026-12-08.md`, and the row cites it.
- P1 (critic, independent-thinker): the held-out pool sits 1 run below baseline, on the D3 limit; the row now says so and names the miss. The `security-review:paraphrase` drop (2 of 4 to 0 of 4) is a threat-model query that the pre-registered rule scored as a non-gating own query. The row names it as debt with a trigger.
- P1 (independent-thinker): "the guarded set is unchanged" needed its basis. The ADR-041 amendment now says tracked files, states the directory-prefix match, and says the guard no longer matches the old path.
- P2 (architect): the 825 saving had no measurement source; the row now cites the command and both commits.
- P2 (independent-thinker, security): the old-path parenthetical in ADR-041 item 1 read as still guarded; it is removed there, and the rules file names the amendment instead.
- P2 (security, critic): ADR-115 line 135 described the pre-fold reword plan; it now says the measurement predates the fold and that `excludedFiles` replaces the reword plan.

### Agent Positions

- **Architect**: Accept with fixes (1 P1, 2 P2). ADR-041 text matches the code; ADR-115 line 63 matches `hermes.yaml`.
- **Critic**: Accept with fixes (1 P0, 2 P1, 2 P2). Numbers match the raw rows.
- **Security**: Accept with fixes (2 P2). No guarded input dropped; `GUARDED_DIRS` unchanged.
- **Analyst**: Accept with fixes. All six citations VERIFIED; `vulnerability-patterns.md:23` and `security-scan.md:169` hold.
- **Independent-thinker**: Accept with fixes (2 P1, 2 P2).
- **High-level-advisor**: Accept with fixes (P0 on "Admitted"). Its preferred route, a stub at the old reference path to keep the agent file byte-identical, is not taken here: it would leave a non-skill `security-scan` directory in the plugin roots. The choice goes to the fold's owner with the PR.

### adr-generator exit gates

- Claims ledger: NOT RUN as a separate file; the analyst seat checked each cited path and line.
- Documentation accuracy (`doc-accuracy`): NOT RUN.
- Self-consistency: the architect and critic seats found no contradiction after the fixes above.
- Refuting seat: the analyst seat ran (haiku) and returned no factual finding left unfixed.

### Open items, not changed

- `docs/training/install-on-every-host.md:347` and `:353` name the old skills in the Hermes migration history; they stay as history.
- No seat re-reviewed the text after the fixes.
