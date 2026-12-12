# ADR-127 Amendment 2026-12-12 claims ledger

Claims in `## Amendment 2026-12-12` and the edited Decision 2 and Decision 8 lines of `.project-toolkit/architecture/ADR-127-workflow-skills-are-script-drivers.md`. Pilot commit `b532302996` (2026-12-12) is on branch `refactor/adr-127-ship-driver-v2` (issue #7586). It is present in the local object store; it is not on `origin/main`.

| # | Claim | Kind | Command | Result |
|---|-------|------|---------|--------|
| 1 | `scripts/validation/skill_size.py:72` is the 12,288 B warning line | path | `sed -n 70,72p scripts/validation/skill_size.py` | VERIFIED: line 70 `SKILL_BYTE_TARGET: int = 20_480`, line 71 `SKILL_BYTE_LIMIT: int = 24_576`, line 72 `SKILL_BYTE_WARNING: int = 12_288` |
| 2 | Owner decision D18 Option C, 2026-12-12, issue #7581: the cap excludes shared partials | quote | `.claude/skills/github/scripts/issue/get_issue_comments.py --issue 7581` | VERIFIED: comment 7656931572 says "D18 ruling (Option C, approved 2026-12-12)" and "clarifying that the `12 KiB` (`12,288 B`) cap excludes shared partials" |
| 3 | Rendered `src/claude/skills/ship/SKILL.md` is 18,551 B at `b532302996` | count | `git show b532302996:src/claude/skills/ship/SKILL.md \| wc -c`; also `render` from `build/scripts/skill_template_grammar.py` on the template and partials at that commit | VERIFIED: 18551 both ways |
| 4 | Partial source sizes 4,731 / 2,985 / 614 / 183 B, total 8,513 B | count | `git show b532302996:templates/skills/partials/<slug>.mustache \| wc -c` | VERIFIED |
| 5 | The four partials add 8,038 B to the rendered file | count | full render minus render of the template with the four tag lines removed | VERIFIED: 18551 - 10513 = 8038. Each partial's `{{! }}` comment lines account for the 475 B difference (4435 + 2890 + 559 + 154 = 8038) |
| 6 | Template is 10,613 B; without tag lines it renders to 10,513 B | count | `git show b532302996:templates/skills/ship.SKILL.md.tmpl \| wc -c`; render of stripped template | VERIFIED |
| 7 | Skeleton: frontmatter 924 B, six locator blocks 2,036 B, STOP table 1,161 B, total 4,121 B | count | Python over the rendered file: bytes through the closing `---`; fenced blocks containing `ptk_run`; lines starting with `\|` | VERIFIED. The #7581 audit reports 925 / 2,030 / 1,177 B (4,132 B) by an unstated method. The 11 B difference does not change the conclusion |
| 8 | STOP table is a header, a separator, and 11 rows | count | `git show b532302996:src/claude/skills/ship/SKILL.md \| grep -n '^\|'` | VERIFIED: lines 142 to 154 |
| 9 | 12,159 B of 12,288 B taken; 129 B left | count | 8,038 + 4,121; 12,288 - 12,159 | VERIFIED (arithmetic) |
| 10 | `claude-model-patches` restored in PR #8107 | behavior | `git log -1 --format=%s fa54cf9969`; `git show fa54cf9969`; `git merge-base --is-ancestor fa54cf9969 origin/main` | VERIFIED: subject ends `(#8107)`; message says the model-patches prune regressed the ship suite and the partial is restored; ancestor of `origin/main` |
| 11 | `always-on-preamble` added in PR #7906 on 2026-11-29 | behavior | `git log --diff-filter=A --format='%h %cs %s' -- templates/skills/partials/always-on-preamble.mustache` | VERIFIED: `26bcb3c068 2026-11-29 ... (#7906)` |
| 12 | `boil-the-lake` added in PR #7995 on 2026-12-03 | behavior | same, for `boil-the-lake.mustache` | VERIFIED: `95598b94d1 2026-12-03 ... (#7995)` |
| 13 | All four partials are shared under the amendment's definition | count | `grep -l "^ *{{> *<slug> *}} *$" templates/skills/*.SKILL.md.tmpl \| wc -l` on `origin/main` `bf608a7ba5` (2026-12-12) | VERIFIED: claude-model-patches 4, always-on-preamble 49, boil-the-lake 9, completion-tail-audit 3 |
| 14 | `render(tmpl_path, partials_dir)` exists in `build/scripts/skill_template_grammar.py` | path | `grep -n "^def render" build/scripts/skill_template_grammar.py` | VERIFIED: line 332 |
| 15 | `render` rejects an empty partial file, so the measure strips tag lines rather than binding empty partials | behavior | render with empty partial files | VERIFIED: `PartialNewlineError: partial missing exactly one trailing newline` |
| 16 | `scripts/validation/instruction_bytes.py` exists and the partial's own comment names it | path | `ls scripts/validation/instruction_bytes.py`; partial line 2 | VERIFIED |
| 17 | No byte-budget test exists in `tests/skills/ship` at `b532302996` | absence | `git grep -n -i '12_288\|12288\|SKILL_BYTE\|byte' b532302996 -- tests/skills/ship tests/skills/push-pr` | VERIFIED for that scope: hits are stdout `MAX_BYTES` caps and fake binaries, none a SKILL.md byte budget |
| 18 | `SPEC-ship-driver.md` has no 12 KiB rule | absence | `grep -n "KiB\|12,288\|12288" .project-toolkit/specs/SPEC-ship-driver.md` | VERIFIED: no match |
| 19 | The amendment changes no script | behavior | `git diff --stat origin/main` on the branch | VERIFIED: the ADR, the spec, this ledger, and debate log 8, all Markdown under `.project-toolkit/` |
| 20 | `SKILL_BYTE_TARGET` is 20,480 B and `SKILL_BYTE_LIMIT` is 24,576 B | path | `sed -n 70,71p scripts/validation/skill_size.py` | VERIFIED |
| 21 | `skill_size.py` scans `.claude/skills` and `src/copilot-cli/skills`, not `src/claude/skills` | behavior | `sed -n 120p scripts/validation/skill_size.py` | VERIFIED: `_SKILL_TREE_PREFIXES: tuple[str, ...] = (".claude/skills", "src/copilot-cli/skills")` |
| 22 | `skill_size.py` warns above the warning value and fails above the limit unless `size-exception` is declared | behavior | read `check_skill_size`, `scripts/validation/skill_size.py:205` onward | VERIFIED: measures `len(raw)` of the whole file |
| 23 | Copilot mirror `src/copilot-cli/skills/ship/SKILL.md` is 18,669 B at `b532302996`; headroom 1,811 B; Claude headroom 1,929 B | count | `git show b532302996:src/copilot-cli/skills/ship/SKILL.md \| wc -c`; 20,480 minus each | VERIFIED |
| 24 | No partial includes another partial on `bf608a7ba5` (2026-12-12) | absence | `grep -l '{{>' templates/skills/partials/*.mustache` (whole partials directory) | VERIFIED: no match |
| 25 | ADR-127 was added on 2026-11-25, before PR #7906 (2026-11-29) | behavior | `git log --diff-filter=A --format='%h %cs' -- .project-toolkit/architecture/ADR-127-workflow-skills-are-script-drivers.md` | VERIFIED: `bb7319281d 2026-11-25` |
| 26 | `_PARTIAL_TAG_RE` and `_is_standalone` exist in the grammar module | path | `grep -n "_PARTIAL_TAG_RE =\|def _is_standalone" build/scripts/skill_template_grammar.py` | VERIFIED: lines 110 and 170 |
| 27 | The `ship` frontmatter at `b532302996` declares no `size-exception` | absence | `git show b532302996:src/claude/skills/ship/SKILL.md \| head -20 \| grep -c size-exception` | VERIFIED: 0 |
| 28 | The `skill_size.py` scan does not follow the `.claude/skills/ship` symlink, so only the Copilot mirror of `ship` is measured | behavior | `git ls-files -s .claude/skills/ship`; `uv run python scripts/validation/skill_size.py` on `bf608a7ba5` (2026-12-12) | VERIFIED: mode `120000` (symlink); the scan lists `src/copilot-cli/skills/ship/SKILL.md` only |

## Gate results

1. Claims ledger: VERIFIED (this file).
2. Documentation accuracy: VERIFIED by rows 1 to 28 against the working tree and `b532302996`.
3. Self-consistency: Decision 2 points to the amendment for the measure; Decision 8 bullet points to it for the test; the amendment items 3 to 6 match. `SPEC-skill-driver-shape.md` R5 item 4 states the same two numbers. No contradiction found.
4. Refuting seat: the `analyst` seat of the panel ran it (debate log 8, round 1). It found the `skill_size.py` scope error (row 21) and missing rows; rows 20 to 27 close them.
