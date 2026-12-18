# Security Review: security-review fold (ADR-131 Decision 2 item 5)

- **Date**: 2026-12-09
- **Reviewer**: the repository `security` agent (model `claude-opus-5-5`), full context.
- **Scope**: branch `refactor/fold-security-into-security-review` at `bd434b8ce` plus the uncommitted ADR edits, diff against merge base `d562b4799` (116 `diff --git` entries). The generated mirror trees and the eval row data are left out of the diff; the agent read the mirror trees in the working tree. Later commits fix LOW-002 (`fc4677a9d`, then `7c3ccdcf1`), change the `security-review` description to a well-formed SKIP route, merge origin/main `e38367164`, and change eval rows, the report, ADR text, this record, and test files; the `/review` security axis of the merge marker covers the final tip.
- **Change reviewed**: `threat-modeling` and `codeql-scan` fold into `security-review`. `security-scan` stays its own skill because the eval-gated `security` agent reads `skills/security-scan/references/`. Its references, scripts, and every agent file are unchanged from main; only its `SKILL.md` cross-references are repointed from the two folded names to `security-review`.
- **Verdict**: PASS WITH FINDINGS. Critical 0, High 0, Medium 0, Low 3: LOW-001 and LOW-002 fixed in this PR, LOW-003 open.
- **Final-tip review**: the `/review` security axis (the `security` agent, model `claude-opus-5-5`, full diff) reviewed `68ed58907`: PASS, Critical 0, High 0, Medium 0, Low 3. Its lows: LOW-003 below; an inferred gap that predates this PR (a retargeted `.claude/skills/security-review` symlink is not a guarded name, CWE-59, the same as the old `codeql-scan` link); and the stale Hermes table, re-run below. Round 2 of the security axis reviewed `937b54120` (after the merge of origin/main `0f422dfe0`): PASS, Critical 0, High 0, Medium 0, one counted Low (LOW-003). The `/review` marker commit names the security axis verdict on the final tip.
- **Replaces**: the first record of 2026-12-08, which reviewed a three-skill fold at merge base `efdcb043f`. That fold no longer exists, so that verdict and its findings are void.

## Checks that passed

- **CodeQL scanner-input guard.** `GUARDED_SCRIPT_DIR` in `src/claude/skills/review/scripts/codeql_scanner_guard.py:53` is `skills/security-review/scripts/codeql`, matched by containment under any parent. `GUARDED_DIRS` is unchanged. The only tracked file in that directory is `invoke_codeql_scan.py`, the only file the old `codeql-scan/scripts/` held. No guarded input dropped. No workflow, lefthook, `build/`, or `scripts/validation/` file names the old paths.
- **Path setup, imports, command execution.** The three STRIDE scripts moved and keep `parents[3] / "lib"`, which still resolves to `src/claude/lib`. The CodeQL wrapper imports the standard library only, finds the repository root with `git rev-parse`, and runs `subprocess.run` with a list and no shell. No `shell=True`, `eval`, or `exec` added. `generate_mitigation_roadmap.py` has one more change: its `RISK_ORDER` constant moved above the `Threat` dataclass, so the moved file no longer forms a new duplicate-code clone with `chaos-experiment/scripts/validate_experiment.py`. The ADR-047 bootstrap literals are unchanged.
- **Hermes `quality` pack.** `templates/platforms/hermes.yaml` drops `codeql-scan` and `threat-modeling` from the pack list. At the review date, `security-scan` was excluded. After #8157 (`8ad7cd06e8`), it ships in `delivery` and this fold leaves it there. The moved files ship under `security-review`, as they shipped under the two old skills.
- **Prompt and reference text.** The mode table and intents route only to the skill's own references. No new authority, tool grant, or widened trust.
- **Baselines and guard corpus.** One-for-one re-keys with the same counts. `scripts/skill_description_budget.json` ceilings go down. No entry loosened.
- **Agent files.** No diff entry touches `src/claude/agents`, `templates/agents`, `src/vs-code-agents`, or `.github/agents`. `templates/agents/security.shared.md` still names `skills/security-scan/references/`, and those files exist.

## Hermes guard

Pinned hermes-agent `63d0b94120027d487c9a5235b9ec64b696af1b26` (`hermesCommit`), `scan_plugin(Path(p), source="local")`. Before the merge of origin/main `0f422dfe0`, runs at `fc4677a9d` and on the tree of the commit after `68ed58907` gave the same result:

| Target | Verdict | Findings |
|---|---|---|
| `src/hermes/project-toolkit-quality` on this branch | safe | 49 medium, 7 low |
| the same pack at `d562b4799` (main) | safe | 49 medium, 7 low |
| `.../skills/security-review` on this branch | safe | 2 medium, 1 low |

After that merge, on the working tree of the commit that follows `937b54120` (2026-12-09):

| Target | Verdict | Findings |
|---|---|---|
| `src/hermes/project-toolkit-quality` on this branch | safe | 50 medium, 9 low |
| the same pack at `0f422dfe0` (main) | safe | 50 medium, 9 low |
| `.../skills/security-review` on this branch | safe | 2 medium, 1 low |

The pack counts rose on main with the `technical-writing` fold, not with this branch: branch and main match at both points. A third run after the merge of origin/main `824ea71ee` (the `memory` fold, 2026-12-09) gave the same counts: the pack at 50 medium, 9 low on both the branch and `824ea71ee`, and `security-review` at 2 medium, 1 low.

NOT RUN: `tests/e2e/test_hermes_plugin_smoke.py` (live Hermes install).

## Findings

| ID | Severity | Status | Finding | Fix |
|---|---|---|---|---|
| LOW-001 | Low (3/10) | Fixed | This record, the ADR-131 row, the debate log, and the eval report described the three-skill fold. | All four rewritten for the two-skill fold in this PR. |
| LOW-002 | Low (2/10), CWE-284 | Fixed | `references/threat-modeling.md` kept a one-sentence Serena write guard; the worktree test, the no-shell rule, and "Delete or rename only when asked" were gone, next to an example that calls `mcp__serena__write_memory`. | `7c3ccdcf1` renders the full `serena-worktree-write-guard` partial into `security-review/SKILL.md`, and the reference points at that section. (`fc4677a9d` first pasted the text into the reference; the NL structural debt ratchet refused the copy.) |
| LOW-003 | Low (2/10), CWE-1059 | Open | The deleted `codeql-scan` skill carried the always-on preamble. `security-review` is in `DEFERRED` in `tests/build_scripts/test_always_on_preamble.py` (issue #7885: size and instruction-byte gates, ADR-127 decision 7), so the CodeQL procedure loses the evidence-state and refusal rules. `security-review/SKILL.md` still says to treat ingested content as data, so the untrusted-content rule holds. | Add the preamble to `security-review` when issue #7885 moves it out of `DEFERRED`. Outside this fold; flagged in the PR body. |
