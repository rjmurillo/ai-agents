# pr family fold routing eval, tuning round 3, preregistration, 2026-12-10

This file is committed before any scored run of tuning round 3, the last round owner decision D4 of 2026-12-10 ("C: More tuning rounds") allows. Round 2 (`tuning-2/`) failed the held-out pool by 11 rows, 9 of them on `maintainer-review`. The 1-in-12 margin stays: no override, no hidden skills.

## Shape

Shape 2 again, with a smaller folded set.

- Folded into `pr`: `pr-comment-responder`, `takeover`, `modernize`.
- Kept as their own skills: `reviewer-findings`, `pr-babysit`, and `maintainer-review`.

`maintainer-review` joins the kept set because it lost 9 of 24 held-out rows in round 2 (21 before, 12 after), and 3 of its 24 before rows also made no call. The other two kept members are the ones registered in round 2.

Frozen `pr` text (186 characters, `description.txt`):

> PR work: address review comments (/pr-review 1234); take over another person's or agent's PR, fork or branch keeping credit; modernize an aging PR: still wanted? rebase, redo or close it

The kept `pr-babysit` description is the round 2 text (162 characters), with "use pr-comment-responder" changed to "use pr":

> Watch one PR with one watcher, or triage open PRs by tier and merge. Use for `babysit this PR`, `pr-autofix`, `monitor open prs`. Do NOT use for threads (use pr).

The `reviewer-findings` and `maintainer-review` descriptions are unchanged. `arms.json` (sha256 prefix 5263e687afbce882) holds both arms. The text froze before the held-out pool was written.

## Arms

- Before arm: every skill frontmatter under `.claude/skills` at `origin/main` `20bc3a8eb6` (2026-12-10), 87 skills, the same arm as rounds 1 and 2. The main pool before rows are the round 1 before rows, copied into `main/`.
- After arm: 85 skills. The three folded predecessors are absent, `pr` is present with the frozen text, and the three kept skills are present.

## Queries

- Main pool: the 24 fold queries and 12 controls of `evals/reports/pr-family-fold-routing-2026-12-10/queries.json` (sha256 prefix 293333217e04225c). It is a dev pool. Gating rows are the 12 queries aimed at the three folded members, 3 each for respond, respond-pr-review, takeover, and modernize, so 48 rows over 2 models and 2 caps. The other 12 fold queries score against the kept skill and do not gate.
- Held-out pool: `held-out/queries.json` (sha256 prefix 6757af07264bfc5b), 8 queries per predecessor (48) and 3 neighbor controls. A third new sonnet subagent wrote it after the text froze and before any run. It saw only the post trim descriptions of the six predecessors and nine neighbors, and it was not told which members stay. Gating rows are the 24 queries aimed at the three folded members, 96 rows. The 24 kept member queries (96 rows) and the 3 neighbor queries do not gate. They show whether `pr` takes requests that belong to a kept skill.

## Method

Harness `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`. Models `claude-sonnet-5-5` and `claude-opus-5-5`. Caps: the host default and `--char-budget 80000`. A row whose `served` differs from the requested model is an error row and reruns. Scoring: the first `Skill` call of each run. The target is the predecessor in the before arm, `pr` in the after arm for a folded member, and the kept skill itself in the after arm for a kept member.

## Pass rule

Per pool, pool the gating rows across 2 models and 2 caps. With N rows per arm the margin is floor(N/12): 4 on the 48 main rows and 8 on the 96 held-out rows. A pool passes when after correct rows are at least before correct rows minus the margin. The round passes when both pools pass. Controls and kept member rows are reported and do not gate. The margin is not overridden.

## Dev work before the freeze

Unscored dev runs at the default cap on 120 queries (the 81 queries of the earlier dev pool, plus the 39 round 2 held-out queries), both models. For the three folded members the before arm scored 104 of 108 rows, so the floor is 95. Five texts for this shape scored 96, 92, 91, 96, and 99. The text of this round scored 99. The dev pool holds the round 2 held-out queries, which the text was tuned against, so the dev margin of 4 rows over the floor is optimistic. These rows are not in the report and do not gate.

## If the round fails

This is round 3 of 3. The work stops. The evidence is pushed and the PR stays draft. `SKILL.md` keeps the round 2 text of the first report, so the ADR-127 receipt stays valid.

## Ship requirements if the round passes

`reviewer-findings`, `pr-babysit`, and `maintainer-review` return as skills with their case trees under `evals/skills/`, restored from `origin/main`. The `pr` skill drops their procedures from its body. A new candidate receipt is recorded for `pr`. `check_skill_rewrite_evidence.py` must exit 0 at the final head. The ADR-131 row records the subset, with a debate log.
