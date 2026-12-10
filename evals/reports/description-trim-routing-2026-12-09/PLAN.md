# Final routing evaluation plan, 2026-12-10

This file replaces the round 4 root plan. Round 4 used the stale base `824ea71ee`, and its `arms.json` did not match the branch after the `llm-council` and `stuck-detection` reverts. Treat round 4 as diagnostic history. Do not use it as evidence for this catalog. Its files remain in Git history before this report replacement.

## Candidate and base

- Candidate: branch `refactor/trim-skill-descriptions-copilot-15k`, commit `505e14b8c`, with every generated skill output regenerated.
- Before arm: `origin/main` at `bfa03762d`, the merge base in use for [PR #8105](https://github.com/rjmurillo/ai-agents/pull/8105).
- Catalog source: `.claude/skills`, extracted by `evals/skill-description-routing/extract_arms.py`.
- Final extraction: 87 skills in each arm, 55 changed descriptions, and no non-description frontmatter diffs.
- The catalog represents all 69 `src/copilot-cli/skills` descriptions. Every Copilot description that differs from `origin/main` appears in `changed.json`.
- Current `origin/main` folds `context-gather` and `context-hub-setup` into `research`, so both arms omit those skills. The canonical query file retargets their old rows to `research`.
- `llm-council` and `stuck-detection` match byte for byte between arms and do not appear in `changed.json`.

## Final round 5 trims

The round 5 trim set closes 115 ListingChars beyond the round 4 branch measurement. It keeps the named high-value triggers in the descriptions and keeps negative routing clauses in compressed form:

| skill | delta | change |
|---|---:|---|
| `plan` | -6 | compress `run or resume` and `update or close` |
| `threat-modeling` | -21 | drop the leading action verb while keeping OWASP and STRIDE |
| `review` | -4 | drop the connector `For` |
| `pr-comment-responder` | -17 | remove repeated `on pull requests` |
| `observability` | -15 | remove repeated `agent usage` |
| `modernize` | -13 | compress the merge-resolver negative target while keeping `agent` for the Copilot exclusion gate |
| `cva-analysis` | -5 | remove the repeated `what` in the summary phrase |
| `takeover` | -6 | compress the article before `contributor` |
| `retrospective` | -11 | compress noun phrases while keeping `checkpoint this` |
| `technical-writing` | -17 | compress stale-doc checks to `doc accuracy` |

Measured Copilot totals after generation: 8,235 description chars and 15,614 ListingChars. A blob-level measurement of current `origin/main` gives 69 entries, 12,038 description chars, and 19,417 ListingChars. The measured saving is 3,803.

## Query corpus

The final `queries.json` concatenates:

1. the 347 canonical verbatim, close, paraphrase, and boundary rows in `evals/skill-description-routing/queries.json`;
2. the 233 prior independent heldout rows from rounds 1 to 3. This set excludes the 96 round 4 `heldout-final` rows because the description author wrote those rows;
3. 21 deterministic `exact-trigger` rows. Each row quotes a positive trigger present in the before description, absent from the after description, and absent from existing exact queries. Example: `write an ADR`;
4. 110 replacement `heldout-final` rows, two per final changed skill. An independent Claude Sonnet 5.5 delegate wrote them from `before-descriptions.json` and `changed.json` only. Its instructions barred candidate descriptions, current skill files, diffs, eval outputs, and the contaminated round 4 rows. The parent did not read the replacement query text while writing the candidate descriptions.

The corpus has 711 rows. Validation passed: no duplicate ids, no missing targets, exact independent-row key sets, two independent rows per changed skill, and 343 rows in `heldout-queries.json`. After those rows landed, the deterministic Copilot routing-exclusion gate required the `modernize` agent wording and a two-character compensating trim in `cva-analysis`. Those edits used no eval score or replacement query text.

## Runs

Run the registered harness fresh. Do not resume round 4 JSONL rows because their catalog is stale.

```bash
uv run python evals/skill-description-routing/route_cli.py \
  --arms evals/reports/description-trim-routing-2026-12-09/arms.json \
  --queries evals/reports/description-trim-routing-2026-12-09/queries.json \
  --out evals/reports/description-trim-routing-2026-12-09/<file>.jsonl \
  --models <full-model-id> --workers 2 [--char-budget 80000]
```

Planned cells:

- `claude-sonnet-5-5`, default cap
- `claude-opus-5-5`, default cap
- `claude-sonnet-5-5`, `--char-budget 80000`
- `claude-opus-5-5`, `--char-budget 80000`

Each cell has 1,422 arm rows: 711 queries times before and after. Rows are append-only. The harness may retry an error row once in a second invocation; the last non-error row for a run wins. Rows whose serving model differs from the requested model are errors and do not score.

Credential plan: the local Claude gateway pair from the operator's Claude hub settings. The report records only the step and endpoint host, never the token.

A partial first attempt ran against the catalog before the deterministic Copilot routing-exclusion fix. That attempt stopped before completion, moved out of the report inputs, and contributes no rows. The evidence run starts after the final extraction and uses the full 711-row corpus from its first row.

## Per-skill pass rule

Pool all scored query pairs targeting a changed skill across the four cells. Let `N` be the number of scored pairs for that skill and `k = floor(N / 12)`.

- Own-route gate: `after` correct rows must be at least `before` correct rows minus `k`.
- Intrusion gate: in rows for other queries, `after` routes into the skill must be no more than the `before` count plus `k`.
- A skill with zero scored pairs fails the evidence requirement as unscored.
- Report `heldout-final` on its own; it does not gate.

A failed changed skill must revert to its before description, or the PR cannot claim the routing evidence passes. Do not reword after reading heldout rows; that would contaminate the evidence.

## Aggregate evidence

Run `score.py` on the two default-cap files and again on the two lifted-cap files. Report G1 to G4, served-model counts, excluded error pairs, listing counts, token totals, and wall time for each model. Keep the default and lifted results apart.

Claude Code writes the model-visible `skill_listing` attachment in its session transcript when session persistence stays on. The routing rows use `--no-session-persistence`, so after the routing runs finish, run `observe_listing.py` for four small observer probes with persistence on: before and after, at default and lifted caps. It parses the attachment into a skill visibility map. Then split scored rows by whether the target skill appeared with a description or by name only in each arm. These observer probes do not change the preregistered gates.

The registered harness drives Claude Code only. It has no Copilot CLI arm. `score.txt` must record Copilot-arm debt rather than claiming host evidence.
