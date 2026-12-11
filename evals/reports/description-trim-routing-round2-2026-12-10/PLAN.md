# Round 2 routing evaluation plan, 2026-12-10

Owner decision D4 (2026-12-10): more tuning rounds, keep the 1-in-12 margin, no override, no hidden skills. This plan is registered before any `route_cli.py` call on this catalog. No probe has run.

## Candidate and base

- Candidate: branch `refactor/trim-skill-descriptions-round2`, text frozen at commit `3748fe103`, with every generated skill output regenerated.
- Before arm: `origin/main` at `20bc3a8eb`, which holds the merged [PR #8105](https://github.com/rjmurillo/ai-agents/pull/8105) catalog.
- Catalog source: `.claude/skills`, extracted by `evals/skill-description-routing/extract_arms.py`.
- Extraction result: 87 skills in each arm, 22 changed descriptions, no non-description frontmatter diffs, description chars 12,842 before and 12,031 after.
- Changed skills: adr-generator, adr-review, build, context-optimizer, evidence-provenance, github, llm-council, memory, orphan-ref-validator, pipeline-validator, programming-advisor, push-pr, research, security-scan, skill-doctor, skillforge, skillify, software-engineering-library, spec, stuck-detection, technical-writing, using-serena-symbols.
- Copilot listing at 3748fe103: 16,878 ListingChars on main (20bc3a8eb), 16,067 on the candidate, saving 811 before any revert.
- Skills left alone on purpose: the PR-family fold set (pr-comment-responder, pr-babysit, maintainer-review, reviewer-findings, takeover, modernize), threat-modeling, codeql-scan, security-review (parked fold #8086), and every skill with an exact-literal description pin (retrospective, observability, autoplan, work-operating-model).
- `security-scan` and `spec` appear in the parked #8086 diff. That diff changes neither description line, so the trims do not conflict.

## Query corpus

`queries.json` holds 799 rows:

1. The 711 rows of the 2026-12-09 final corpus: canonical verbatim, close, paraphrase, and boundary rows, the prior independent heldout rows, 21 exact-trigger rows, and 110 `heldout-final` rows. Every target still exists in both arms.
2. 88 fresh `heldout-r2` rows, four per changed skill, two plain and two neighbour-tempting. An independent Claude Sonnet 5.5 delegate wrote them after the text froze. Its inputs were `changed.json` and `before-descriptions.json` only. It read no candidate description, diff, template, report, or query file. The parent has not read the query text.

The corpus has 234 rows aimed at the 22 changed skills, at least 3 per skill before the new pool, and 322 after it. The remaining rows act as neighbour rows for the intrusion gate. They include the targets of every removed pointer: buy-vs-build-framework, skillopt, validate-pr-description, ship, memory-search, plan, review, spec, programming-advisor.

## Runs

```bash
CLAUDE_CONFIG_DIR=$HOME/.claude-hub uv run python evals/skill-description-routing/route_cli.py \
  --arms evals/reports/description-trim-routing-round2-2026-12-10/arms.json \
  --queries evals/reports/description-trim-routing-round2-2026-12-10/queries.json \
  --out evals/reports/description-trim-routing-round2-2026-12-10/<file>.jsonl \
  --models <full-model-id> --workers 2 [--char-budget 80000]
```

Cells, each 1,598 arm rows (799 queries times before and after):

- `claude-sonnet-5-5`, default cap
- `claude-opus-5-5`, default cap
- `claude-sonnet-5-5`, `--char-budget 80000`
- `claude-opus-5-5`, `--char-budget 80000`

Rows are append-only. An error row may retry once; the last non-error row wins. Rows served by a model other than the requested one are errors.

## Per-skill pass rule

Pool all scored pairs across the four cells. For each changed skill, `N` is the count of pairs aimed at it and `k = floor(N / 12)`.

- Own gate: `after` correct must be at least `before` correct minus `k`.
- Intrusion gate: over pairs aimed at other skills, `after` first-route into the skill must be at most the `before` count plus `k`.
- `N == 0` fails as unscored.
- Every row gates, including the `heldout-r2` pool, which is also printed as its own column. This is stricter than the 2026-12-09 plan, which left `heldout-final` report-only.
- A failing skill reverts to its before text. No second rewording in this PR.

`per_skill_gate.py` in this directory loads and pairs rows through the 2026-12-09 script on main (`608ad5b40`), applies the gate rules above, and exits 1 on any failure.

## Out of scope

The Copilot CLI host has no arm in this harness, so the evidence is Claude Code routing only. That debt carries forward from the 2026-12-09 report.
