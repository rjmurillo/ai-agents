# ADR-131 Amendment 2026-12-28: claims ledger

Scope: the retire of `windows-image-updater`. Checked on 2026-12-28 against the branch `refactor/retire-windows-image-updater`, base `9e4800e40e` (2026-12-28).

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| 1 | The owner ordered the retire on 2026-12-28 | quote | Read the owner message in the work session | VERIFIED there. The session is not readable from the repository |
| 2 | 22 of 24 runs called a wrong skill after the retire, 0 of 24 before | count | Count `outcome` by `arm` for rows with `skill` = `windows-image-updater` in `evals/reports/windows-image-updater-retire-routing-2026-12-28/*.jsonl` | VERIFIED: before 24 correct; after 22 wrong, 2 none |
| 3 | The wrong calls went to `autoplan` (18) and `pipeline-validator` (4) | count | Count `first` in the same rows | VERIFIED |
| 4 | Requests for `pipeline-validator` kept their route in 24 of 24 runs | count | Same files, `skill` = `pipeline-validator`, `arm` = `after` | VERIFIED: 24 correct, and 24 correct before |
| 5 | The harness margin is +0.03 | quote | Read `evals/reports/ado-skill-retire-routing-2026-12-04.md`, Method | VERIFIED |
| 6 | The `azure-devops` pack lists `pipeline-validator` only | path | Read `templates/platforms/hermes.yaml`, key `azure-devops` | VERIFIED |
| 7 | The retire frees 191 ListingChars per listing root | count | 93 + `len(name)` 21 + `len(description)` 77 | VERIFIED |
| 8 | The only shipped file that names the skill is `src/muse/README.md`, in the cleanup line that moves an old copy aside | absence | `git grep -n windows-image-updater -- src templates .claude .agents` | VERIFIED: one match, `src/muse/README.md:72` |
| 9 | ADR-115 Amendment 2026-12-19 states that both skills stay together | quote | Read `ADR-115-native-plugin-support-per-host.md:267-268` | VERIFIED |
| 10 | The old procedure is readable at `9e4800e40e` | path | `git show 9e4800e40e:src/claude/skills/windows-image-updater/SKILL.md` | VERIFIED |
| 11 | Each listing root is 195 ListingChars under its ceiling | count | `uv run python scripts/skill_description_budget.py` | VERIFIED: 20170 of 20365, 14974 of 15169, 14674 of 14869 |
| 12 | The budget file reserves 200 for issue #7832 | quote | Read `scripts/skill_description_budget.json`, `_comment` | VERIFIED |
| 13 | The delivery pack holds 399 files against a budget of 399; `pipeline-validator` has 12 | count | `git ls-files src/hermes/project-toolkit-delivery`, `packMaxFiles` in `templates/platforms/hermes.yaml`, `git ls-files src/claude/skills/pipeline-validator` | VERIFIED |
| 14 | The spec has the decision rule that this retire overrides | quote | Read `SPEC-skill-catalog-listing-caps.md:135` | VERIFIED |

The critic seat did the refuting work on rows 1 to 10 and found no wrong row. It could not check row 1. No separate refuting seat ran. The author added rows 11 to 14 after the review. The author also rewrote row 8 after the review, when `src/muse/README.md` gained its cleanup entry, so the critic saw only the older row 8. The code reviewers ran the command of the new row 8 and got the same one match.
