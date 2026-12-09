# technical-writing fold routing eval, 2026-12-08

The fold PR moves `doc-accuracy`, `codebase-documenter`, `api-doc-authoring`, `prose-self-check`, and `fix-markdown-fences` into `technical-writing`. ADR-131 Decision 2 item 2 requires queries aimed at a removed skill to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, pooled across models and caps.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers.
- Before arm: every `.claude/skills` frontmatter at `0e61485e8` (2026-12-08), 102 skills, including the five folded skills. After arm: 97 skills, the same set without the five. The tuned after arm (`arms.json`) differs from the untuned one (`round-0-untuned/arms.json`) in the `technical-writing` entry only. Both arms hold `reflect` and `checkpoint`, which a parallel fold removed from `origin/main` while this eval ran.
- `technical-writing` description in the before arm: "Write, edit, or audit docs pages in site conventions and one stylebook. Use for docs edits or fact-preserving Hemingway passes. Not endpoint API guides (use api-doc-authoring)." In the tuned after arm: "Write, edit, or audit docs in one stylebook. Use for Hemingway passes, \"document this API\", stale-doc checks against code, README scaffolds, AI-prose self-check, or broken markdown fences."
- First set (`queries.json`, 26 queries): the 14 `evals/skill-description-routing/queries.json` rows of the five removed skills, retargeted to `technical-writing`; the 2 original `technical-writing` rows; 10 neighbor controls (`adr-generator`, `orphan-ref-validator`, `prompt-engineer`, `review` x2, `spec` x2, `test`, `validate-pr-description` x2).
- Held-out set 1 (`held-out/queries.json`, 15 queries, 3 per removed skill): written before any scored run.
- Held-out set 2 (`held-out-2/queries.json`, 15 queries, 3 per removed skill): written after the description tune and before any scored run of it.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Caps: host default, and `--char-budget 80000`. Every row's `served` equals the requested model. Error rows: 0 of 448 in the tuned round, 0 of 328 in round 0.
- Scoring is by the first `picked` skill. For a folded query the correct pick is the removed skill in the before arm and `technical-writing` in the after arm. The margin is floor(runs / 12) query runs below the before arm, pooled over the five folded skills.

## Round 0 and the tune

The untuned after arm passed the pooled margin: first set 55 of 56 against 55 of 56; held-out set 1 51 of 60 against 54 of 60, 3 runs below with 5 allowed. A per-skill reading of the same margin failed one skill: held-out `doc-accuracy` reached `technical-writing` in 10 of 12 runs against 12 of 12. One description tune followed: "docs vs code accuracy" became "stale-doc checks against code" (commit `d2d92b858`). Raw rows are in `round-0-untuned/`. Held-out set 1 drove that tune, so it is the tuning signal below. The verdict rests on the first set and held-out set 2.

## Result, tuned after arm

Folded queries correct, before arm and after arm, pooled over 2 models and 2 caps:

| Removed skill | First set | Held-out set 2 | Held-out set 1 (tuning signal) |
|---|---|---|---|
| `api-doc-authoring` | 12/12, 12/12 | 12/12, 12/12 | 12/12, 12/12 |
| `codebase-documenter` | 8/8, 8/8 | 12/12, 12/12 | 12/12, 12/12 |
| `doc-accuracy` | 12/12, 12/12 | 12/12, 12/12 | 12/12, 10/12 |
| `fix-markdown-fences` | 12/12, 12/12 | 12/12, 12/12 | 12/12, 12/12 |
| `prose-self-check` | 11/12, 11/12 | 9/12, 8/12 | 6/12, 6/12 |
| Pooled | 55/56, 55/56 | 57/60, 56/60 | 54/60, 52/60 |
| Runs below baseline, allowed | 0, 4 | 1, 5 | 2, 5 |

Own `technical-writing` queries: 8 of 8 in both arms. Controls: 38 of 40 in both arms; both misses are `review:paraphrase` picking `code-review` (sonnet, both caps, both arms).

Verdict: PASS. First set 0 runs below baseline, held-out set 2 1 run below, both inside the 1-in-12 pooled margin. Each removed skill also stays within 1 run in 12 of its own baseline on both scored sets.

Misses in the tuned after arm:

- `prose-self-check` close query ("run an AI-tell check on my draft paragraph"): opus at 80000 invoked no skill, in both arms.
- Held-out set 2 `prose-self-check` k1 ("Lint this paragraph I wrote for the PR description for AI vernacular"): no skill in all 4 after runs and 3 of 4 before runs.
- Held-out set 1 `doc-accuracy` h1 ("The README says the CLI exits 3 on a config error; read the source ..."): sonnet picked `analyze` at both caps.
- Held-out set 1 `prose-self-check` h1 and h3: no skill, in both arms (6 of 12 either way).

## Cost

Run seconds (sum of rows) and tokens per file in the tuned round. The before-arm rows of the first set and held-out set 1 are byte-identical copies of the round-0 before rows, so each of those files holds 26 or 15 new rows.

| File | Seconds | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|---|
| `default-claude-sonnet-5-5.jsonl` | 315 | 304 | 844,814 | 628,118 | 18,141 |
| `lifted-claude-sonnet-5-5.jsonl` | 291 | 298 | 831,342 | 626,949 | 18,312 |
| `default-claude-opus-5-5.jsonl` | 279 | 286 | 757,845 | 632,212 | 19,914 |
| `lifted-claude-opus-5-5.jsonl` | 272 | 280 | 745,380 | 631,530 | 19,400 |
| `held-out/default-claude-sonnet-5-5.jsonl` | 187 | 192 | 496,004 | 368,596 | 8,874 |
| `held-out/lifted-claude-sonnet-5-5.jsonl` | 177 | 176 | 452,886 | 364,620 | 8,541 |
| `held-out/default-claude-opus-5-5.jsonl` | 117 | 160 | 376,506 | 365,683 | 8,392 |
| `held-out/lifted-claude-opus-5-5.jsonl` | 122 | 160 | 376,593 | 365,892 | 8,682 |
| `held-out-2/default-claude-sonnet-5-5.jsonl` | 165 | 194 | 484,122 | 367,275 | 7,246 |
| `held-out-2/lifted-claude-sonnet-5-5.jsonl` | 119 | 192 | 492,149 | 363,584 | 6,863 |
| `held-out-2/default-claude-opus-5-5.jsonl` | 147 | 166 | 389,054 | 365,917 | 11,884 |
| `held-out-2/lifted-claude-opus-5-5.jsonl` | 139 | 166 | 389,052 | 365,596 | 11,085 |

Round 0 used about the same per row: first-set files 278 to 337 seconds, held-out files 124 to 191 seconds.

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`. The `github-url-intercept` fold report searched `evals/**/*.py` and `scripts/eval/**/*.py` for a Copilot CLI routing harness on 2026-12-08 and found none; no harness was added since.
- The skills-shown-with-description versus name-only split (REQ-5) is not computed. `route_cli.py` records only `listed`, the entry count: 120 in every before row and 115 in every after row. The 102 and 97 skill counts in the arms and the `listed` counts are not reconciled.
- Scoring ran in an inline script, not `score.py`, for the reason the `github-url-intercept` fold report gives: a folded query has a different correct target in each arm.
- `extract_arms.py` reads skill names from the after tree only, and it skips a skill missing at the ref. After `origin/main` removed `reflect` and `checkpoint`, a fresh extraction would drop them from one arm only. The tuned after arm is therefore the round-0 after arm with the `technical-writing` entry replaced.
- One author wrote the description and both held-out sets. Held-out set 2 tests the tuned description on phrasings the tune never saw; it does not remove that bias.
- `prose-self-check` queries often invoke no skill in either arm (6 of 12 on held-out set 1). The eval shows the fold does not lower that rate. It does not show the rate is good.
- 3 queries per removed skill per set is a small sample. Four of five removed skills scored 12 of 12 before on both scored sets, so the eval can show only a drop, not a gain, for them.
