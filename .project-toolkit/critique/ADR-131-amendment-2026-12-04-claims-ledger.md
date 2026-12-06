# Claims Ledger: ADR-131 Amendment 2026-12-04

Scope: the claims that Amendment 2026-12-04 adds to `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md` and the new report `evals/reports/ado-skill-retire-routing-2026-12-04.md`. Checked in the working tree on branch `docs/adr-131-keep-ado-skills`, based on `origin/main` (2026-12-04).

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| 1 | ADR-131 merged as `a7964b6809` on 2026-12-03 | behavior | `git log -1 --format='%h %cs %s' a7964b6809` | VERIFIED: `a7964b6809 2026-12-03 docs(adr): record skill catalog listing budgets and disposition rules (#7961)` |
| 2 | Prior review was 2 rounds, architect and critic | quote | read `.project-toolkit/critique/ADR-131-debate-log.md` Summary | VERIFIED: "Rounds: 2 of 10", "Panel: architect and critic" |
| 3 | The owner accepted ADR-131 and approved the CutList on 2026-12-01 | quote | owner direction relayed in this session, 2026-12-01 | VERIFIED as an owner statement; no repository record before this edit |
| 4 | The owner chose keep on 2026-12-04 | quote | owner direction relayed in this session, 2026-12-04 | VERIFIED as an owner statement |
| 5 | Retire before arm `8ccc4a30f8` is dated 2026-12-03 | behavior | `git log -1 --format='%h %cs' 8ccc4a30f8` | VERIFIED: `8ccc4a30f8 2026-12-03` |
| 6 | Arm files hold 106 skills (before) and 104 (after) | count | `len()` of each arm in the #8001 scratch `arms.json` | VERIFIED: before 106, after 104 |
| 7 | 4 queries at `8ccc4a30f8`: `close` and `paraphrase` for each skill | count | `git show 8ccc4a30f8:evals/skill-description-routing/queries.json`, filter by skill | VERIFIED: 4 ids |
| 8 | Before arm 12 correct per run file; after arm Sonnet 7 none 5 wrong, Opus 4 none 8 wrong, at both caps | count | last row per (arm, id), no error rows, in the 4 committed jsonl files | VERIFIED: same counts in default and lifted files |
| 9 | Wrong-route deltas +0.417 (Sonnet) and +0.667 (Opus) | count | 5/12 and 8/12 minus 0/12 | VERIFIED |
| 10 | Wrong routes by first skill: default Sonnet 2/2/1, default Opus 4/4/0, lifted Sonnet 1/4/0, lifted Opus 4/4/0 (`pr-babysit`/`autoplan`/`analyze`) | count | Counter of `first` on after-arm wrong rows | VERIFIED |
| 11 | `listed` 124 before and 122 after; 0 error rows; served model as requested | count | set of `listed`, `error`, `served` per file | VERIFIED |
| 12 | Token totals and wall seconds in the report Run facts | count | sum of `usage` fields and `seconds` over scored rows | VERIFIED: values copied from the computed output |
| 13 | `pr-babysit` multi-PR automation and merge procedure are GitHub-specific; no pipeline steps | quote | `grep -n -i "github\|azure" src/claude/skills/pr-babysit/SKILL.md` | VERIFIED: line 75 "multi-PR automation, and merge procedure below are GitHub-specific"; lines 66-68 route other hosts to their integration |
| 14 | PR #8001 closed without merge on 2026-12-04 | behavior | `get_pr_context.py --pull-request 8001`; close comment timestamp | VERIFIED: `merged: False`; close comment 2026-12-04T15:28:32Z |
| 15 | PR #8013 merged as `d536ad6c49` on 2026-12-04 | behavior | `get_pr_context.py --pull-request 8013`; `git log -1 --format='%h %cs' d536ad6c49` | VERIFIED: `merged: True`; `d536ad6c49 2026-12-04` |
| 16 | Fold 80000 cap: 93 of 99 before and after on each model; each skill holds | count | `evals/reports/fold-debt-routing-2026-12-04.md` lines 30-47 | VERIFIED |
| 17 | Fold default cap: no folded skill lower; Sonnet 22 to 30 of 33, Opus 24 to 31 of 33 | count | per-skill recompute from `fold-default-*.jsonl`, after target = owner | VERIFIED: per-skill table added to the fold report; totals match lines 32-33 |
| 18 | 9 of 12 folded skills have no line in `docs/training/install-on-every-host.md` (2026-12-04) | count | `grep -c` per skill name | VERIFIED: 9 names at 0; `style-enforcement` 5, `validation-authority` 4, `pr-review` 5 |
| 19 | `templates/platforms/hermes.yaml:80-82` holds the `azure-devops` pack with the two skills | path | `sed -n 78,84p templates/platforms/hermes.yaml` | VERIFIED: line 80 `azure-devops:`, line 82 `skills: [pipeline-validator, windows-image-updater]` |
| 20 | `src/hermes/project-toolkit-azure-devops/` exists | path | `ls src/hermes/` | VERIFIED |
| 21 | No script, test, build file, or workflow reads ADR-131 | absence | `grep -rln "ADR-131" scripts tests build .github` | VERIFIED: no match |
| 22 | `docs/training/install-on-every-host.md` has no `Removed skills` heading | absence | `grep -c "Removed skills"` | VERIFIED: 0 |

## Gate results

1. Claims ledger: VERIFIED (22 rows, plus 6 merge rows below).
2. Documentation accuracy: VERIFIED by rows 13, 18 to 22. One correction applied: the first draft said `pr-babysit` works on GitHub pull requests only; row 13 shows it routes other hosts to their integration.
3. Self-consistency: first pass recorded VERIFIED, and that was wrong. Gate escape: the Impact row for ADR-115 still said the pack leaves the #7591 proposal. Both panel seats found it (debate log, round 1, P0). After the fix, Decision 5 (keep), Decision 6 (pack stays), Decision 7 item 2 (node stays), Consequences, Impact, and Implementation Notes agree.
4. Refuting seat (analyst, haiku): no row refuted. Rows 1, 3 to 7, 14 and 15 UNCHECKABLE in that seat (no git or GitHub access, or owner statements); this ledger records their command results.

## Merge with origin/main `9fb483dff6` (2026-12-05)

Main gained Amendment 2026-12-04 (`world-model-diagnostic`, #8012) and Amendment 2026-12-05 (margin, owner decision D5). The merge keeps both, labels the two 2026-12-04 amendments by subject, and edits main's amendment text in one sentence only (row 23).

| # | Claim | Type | Command or source | Result |
|---|---|---|---|---|
| 23 | Main's "Owner acceptance of the whole record is still pending" is stale; the owner accepted on 2026-12-01 | quote | T3 relay of 2026-12-02: "Richard decision, 2026-12-01: ADR-131 is accepted" | VERIFIED as an owner statement; sentence now says the Status section records the acceptance |
| 24 | Removal PRs #7966 (2026-12-02), #8000 (2026-12-04), #8012 (2026-12-05) merged after acceptance | count | `git log origin/main --grep="(#N)" --format="%h %cI"` | VERIFIED: `479f5b5803`, `e213c9cdfc`, `b6e3b553bd` |
| 25 | None of them added a `## Removed skills` heading | quote | `git show origin/main:docs/training/install-on-every-host.md` heading list | VERIFIED: no such heading at `9fb483dff6` |
| 26 | 9 of 12 folded skills still have no notice line (`9fb483dff6`, 2026-12-05) | count | per-name search of the file at `origin/main` | VERIFIED: 9 names at 0; `style-enforcement`, `validation-authority`, `pr-review` present |
| 27 | No margin is registered for the retire Disposition or the fold debt | quote | ADR-131 Decision 2 item 2 (main): "No other Disposition uses it until the owner registers it for that Disposition." | VERIFIED; both reports now say "registers no margin" |
| 28 | The retire still fails under the 1-in-12 margin | count | wrong routes 5 of 12 and 8 of 12 after, 0 of 12 before | VERIFIED; not stated in the ADR, which uses the harness margin |
