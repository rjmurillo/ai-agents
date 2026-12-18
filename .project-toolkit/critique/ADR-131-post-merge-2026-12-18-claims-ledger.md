# ADR-131 and ADR-049 post-merge note claims ledger, 2026-12-18

Scope: the "Post-merge note, 2026-12-18" paragraph under ADR-131 Amendment 2026-12-17, the reworded ceilings sentence above its table, ADR-049 Decision item 3, line 47 of `.project-toolkit/analysis/ADR-064-amendment-2026-12-18-push-pr-retirement.md`, the `friction` exclusion text in `templates/platforms/hermes.yaml` and its render in `src/hermes/README.md`, the ADR-064 `id:` line, and the frontmatter dates of ADR-049 and ADR-131. Each row ran on branch `refactor/skills-retire-push-pr-2` after merge commit `01ee8b04ce` (2026-12-18).

| Claim | Kind | Command | Result |
|---|---|---|---|
| Main at `2d3436367e` brings #8228, which changes the `ship` scripts | behavior | `git show --stat --format= 2fdfbea5fa` | VERIFIED: `_ship_pipeline.py` and `_ship_repo.py` under `src/claude/skills/ship/scripts/`; `2fdfbea5fa` is an ancestor of `2d3436367e` |
| #8211 adds the `friction` skill | path | `git show --stat --format= 2d3436367e` | VERIFIED: 50 changed paths under `skills/friction/` |
| Ceilings 11,176/20,165, 8,026/14,969, 7,833/14,669 | count | read `scripts/skill_description_budget.json` | VERIFIED |
| The ceilings equal the measured merged corpus | count | `skill_description_budget.py --budget-file scripts/skill_description_budget.json --output-format json` | VERIFIED: measured totals and listings equal the ceilings; exit 0 |
| Copilot CLI listing leaves 331 under 15,000 | count | 15,000 minus 14,669 | VERIFIED |
| `2026-12-18-baseline` ran on main's tree, `overallScore` 0.882, pass rate 0.882 | count | `aggregates.overallScore` and `aggregates.overallPassRate` in its `aggregate-result.json`; receipt `base_commit` | VERIFIED: 0.8817 and 0.8817, base `2d3436367e`, prompt surface `0bfacba50093`. The receipt `trust` block is empty for a baseline |
| `2026-12-18-candidate` ran on the head tree, `overallScore` 0.921, pass rate 0.914, surface equal to candidate 2 | count | same; receipt `prompt_surface_sha256` | VERIFIED: 0.9211 and 0.9140, surface `9de2c4665a1b`, equal to `2026-12-17-candidate-2` |
| Both receipts record `served_model_verified: false` | quote | read both `receipt.json` files | VERIFIED |
| The gate fails with one finding: three trees have a first pass, the owner decides | behavior | `check_skill_rewrite_evidence.py --base-ref origin/main` at `314f41b178` | VERIFIED: "FAIL ship", "1 findings", text "three skill trees have a first whole-corpus pass: the owner decides" |
| The Hermes delivery pack holds 398 files of its 399-file cap (`hermes.yaml`, `src/hermes/README.md`) | count | file count of `src/hermes/project-toolkit-delivery` after `build_all.py` | VERIFIED: 398 (critic seat count); `build_all.py --check` exit 0 |
| The inline `# taste-lint: ignore file-size` comment on ADR-064's `id:` line suppresses the lint and breaks no frontmatter parser | behavior | `taste_lints.py --diff-scope origin/main --format json`; `check_adr_lifecycle.py`; `generate_adr_index.py` | VERIFIED: violations `[]`; lifecycle PASS, none outside the baseline; index regenerated. ADR-064 stays at 500 lines |
| Frontmatter `date` moves to 2026-12-18 on ADR-049 and ADR-131 | quote | ADR-073 frontmatter defaults: `date` is the last-updated date | VERIFIED; ADR-064 already read 2026-12-18 |
| Only the repository owner writes the decision record | quote | `scripts/validation/skill_rewrite_owner_decision.py` docstring | VERIFIED: "CODEOWNERS routes the file to the owner"; the record is valid only with an owner decision cited in the PR body |
| The 2026-12-17 Copilot CLI listing was 14,436 | count | `git show 3eec01e986:scripts/skill_description_budget.json` | VERIFIED |
