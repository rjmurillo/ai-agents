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

- The template diff is the include line plus a blank line. The six generated copies of the skill carry the same 14-line hunk, and the rendered block equals the partial without its comment line.
- The largest copy is 23,605 bytes, under the limit of 24,576.
- `check_skill_rewrite_evidence.py` exits 0 with 0 findings. The receipts' aggregate, skill tree, and prompt surface hashes match a recompute from git.
- On the deterministic graders, each of the 18 gated cases passes 3 of 3 scored runs on both sides. The gate returns ACCEPT with no flip.
- The headline moves from 0.7826 to 0.8406, a difference of 0.058 under the noise floor of 0.0714. The gate records no gain. Of the 1.333 case points gained, 1.0 comes from advisory cases S1 and S2, where the baseline lost runs to errors. The headline difference is not evidence of a gain.
- Added lines, receipts, and commit messages hold no em or en dash.

## Findings

| ID | Severity | Claim | Outcome |
|---|---|---|---|
| F1 | nit, pre-existing | The candidate receipt's `trust.headline.recomputed_overall` holds the baseline headline. The tool writes it that way. | The PR body takes each headline from `aggregates.overallScore`. |
| F2 | nit | The 8 errored baseline runs carry the host error "timed out after 300s" and ran 803 to 822 s. The gate path classes them `harness_or_serving`; the trust path classes them `timeout`. Both are unscored under ADR-057, so the result does not change. | Stated in the PR body with the reviewer's wording. |
| F3 | nit, pre-existing | ADR-130 lines 74 to 77 still say 19 skills are deferred and list skillopt. The test bound still allows 19. | Out of scope. Named in the PR body as a follow-up. |
| F4 | nit, pre-existing | Gap audit row G-101 cites a line number for skillopt text that was already off at the base and moves again with the insert. | Out of scope. Named in the PR body. |
| F5 | nit, pre-existing | The second baseline and the probe aggregate are not committed, and no receipt hashes them. The aggregates hold absolute local paths. | Stated in the PR body: those values are author output. |

The three nits of the earlier check (S1: close-out patches class-level guidance against the request bound; S2: "Repeat until" against the three-attempt stop; S3: hard stop against user override) stand as notes. The body text stays frozen in this change.

## What the Passes Measure

One session per run with the `src/claude` copy of the skill. They do not measure the other five generated copies, that the served model was `claude-opus-5-5` (the traces have no model field), or whether the rules carry over after the skill ends.

## Not Checked by the Reviewer

`build_all.py --check`, the spend ledger rows of these passes, that no earlier whole-corpus candidate pass exists for this tree and corpus, the second baseline and the probe, floor, and oracle aggregates, the served model, held-out case prompts and grader text, the full test suite, `pre_pr.py`, and the PR body.
