# Final Review: skillopt Always-On Preamble (2026-12-24)

| Field | Value |
|---|---|
| Reviewer | Claude Opus 5.5, effort high, a separate agent from the author |
| In place of | gpt-6.2-sol, by Richard's direction 2026-12-24 |
| Date | 2026-12-24 |
| Reviewed SHA | `af9f82d5ad` (2026-12-24), full branch diff |
| Base | `main` at `06d26c174a` (2026-12-24) |
| Rounds | 1 |
| Verdict | APPROVE |

This is not a Sol verdict. An earlier check by the same reviewer model on `1dbdc96151` (2026-12-24), a commit of the branch this one replaces, also returned APPROVE with three nits.

## Result on the reviewed SHA

No blocker and no should. The reviewer confirmed these points:

- The template diff is the include line plus a blank line. The six generated copies of the skill carry the same 14-line hunk, and the rendered block equals the partial `templates/skills/partials/always-on-preamble.mustache` without its comment line. The block starts with "**Always-on rules.** Follow these for the rest of the session, after this skill ends too."
- The largest copy is 23,605 bytes, under the limit of 24,576.
- `check_skill_rewrite_evidence.py` exits 0 with 0 findings. The receipts' aggregate, skill tree, and prompt surface hashes match a recompute from git.
- On the deterministic graders, each of the 18 gated cases passes 3 of 3 scored runs on both sides. The gate returns ACCEPT with no flip.
- The headline moves from 0.7826 to 0.8406, a difference of 0.058 under the noise floor of 0.0714. The gate records no gain. Of the 1.333 case points gained, 1.0 comes from advisory cases S1 and S2, where the baseline lost runs to errors. The headline difference is not evidence of a gain.
- Added lines, receipts, and commit messages hold no em or en dash.

## Findings

| ID | Severity | Claim | Outcome |
|---|---|---|---|
| F1 | nit, pre-existing | The candidate receipt's `trust.headline.recomputed_overall` holds the baseline headline. | The receipts are append-only and stay as written. The last section gives the right values. The PR body takes each headline from `aggregates.overallScore`. |
| F2 | nit | The 8 errored baseline runs carry the host error "timed out after 300s" and ran 803 to 822 s. The gate path classes them `harness_or_serving`; the trust path classes them `timeout`. Both are unscored under ADR-057, so the result does not change. | Stated in the PR body with the reviewer's wording. |
| F3 | nit, pre-existing | ADR-130 lines 74 to 77 still say 19 skills are deferred and list skillopt. The test bound still allows 19. | Out of scope. Named in the PR body as a follow-up. |
| F4 | nit, pre-existing | Gap audit row G-101 cites a line number for skillopt text that was already off at the base and moves again with the insert. | Out of scope. Named in the PR body. |
| F5 | nit, pre-existing | The second baseline and the probe aggregate are not committed, and no receipt hashes them. The aggregates hold absolute local paths. | Fixed after the review: the outputs are committed. See the last section. |

The three nits of the earlier check (S1: close-out patches class-level guidance against the request bound; S2: "Repeat until" against the three-attempt stop; S3: hard stop against user override) stand as notes. The body text stays frozen in this change.

## What the Passes Measure

One session per run with the `src/claude` copy of the skill. They do not measure the other five generated copies. They do not prove that the served model was `claude-opus-5-5`, because the traces have no model field. They do not show whether the rules carry over after the skill ends.

## Not Checked by the Reviewer

- `build_all.py --check`, the full test suite, `pre_pr.py`, and the PR body.
- The spend ledger rows of these passes.
- That no earlier whole-corpus candidate pass exists for this tree and corpus.
- The second baseline, and the probe, floor, and oracle aggregates.
- The served model, and the held-out case prompts and grader text.

## After the Final Review (2026-12-25)

The author added this section. The reviewer above did not read these changes.

- **F5, run outputs.** ADR-127 decision 7 item 9 asks for every run's `--output` file. The 8 outputs that were missing are now beside the two pass folders. `2026-12-24-ten-turn-*.json` holds the second baseline, the probe, the oracle, and the known-bad runs of the deciding corpus. `2026-12-24-six-turn-*.json` holds the 4 runs on the earlier corpus, whose cases stopped at 6 turns; no candidate ran on it. They are plain files with no receipt, so the evidence check does not read them.
- **Body trim.** CI failed on `5a38ce1c5a` (2026-12-25): `test_skill_builders_have_no_warnings` allows a body under 5,000 tokens, and the preamble put this one at 5,720. `20a715efd3` and `44df07b701` (2026-12-25) move detail into `references/`. The body is now 4,937 tokens. The file is 20,471 bytes, under the 20,480 bytes that ADR-127 Amendment 2026-12-12 item 4 allows a rendered driver, so that ceiling is no longer in question.
- **Review of the trim.** A separate Claude Opus 5.5 agent (effort high) read `20a715efd3` and returned CHANGES: three should findings and three nits, each a cue or fact the trim had dropped from the step that needs it. `44df07b701` fixes all six. A new agent of the same model read that commit and returned APPROVE with no findings.
- **Second candidate pass.** The new text made candidate-1 stale, so `2026-12-25-candidate-2` decides now. It ran once on the skill tree of `44df07b701` (2026-12-25): 138 runs, 0 errors, gate ACCEPT, no flip, 18 of 18 gated cases passing every scored run. Its headline is 0.8043 against 0.7826 for baseline-1, under the noise floor of 0.0714, so it is not evidence of a gain. Candidate-1 stays committed as the record of the first text.
- **Merge of main.** `f21f9694b1` (2026-12-25) resolved one conflict in the `DEFERRED` block. The set is empty because `skill-bootstrap` left it on main in #8487.
- **F1, receipt headlines.** The author wrote both candidate receipts with one trust file, and its headline block came from baseline-1. The tool stores that block as given. `trust headline` on each pass's own aggregate returns 0.8406 for candidate-1 and 0.8043 for candidate-2 (2026-12-25), with no mismatch. Receipts are append-only, and the evidence check refuses an edit to one, so both keep the wrong value. The check recomputes the headline from the aggregate, so its result does not depend on that value.
- **Judge rubrics.** CodeRabbit reported that the judge rubrics of cases SO10, SO15, and SO16 lack an expected value. A separate Claude Opus 5.5 agent confirmed it on `48fd593946` (2026-12-25). The rubrics come from #8155, and this change does not touch them. The gate reads deterministic graders only. With every judge score forced to fail, then to pass, the verdict stayed ACCEPT with 18 of 18 stable cases and no flip.
