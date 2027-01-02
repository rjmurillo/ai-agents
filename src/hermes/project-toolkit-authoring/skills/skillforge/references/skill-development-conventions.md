# .claude/skills/

Every `SKILL.md` is generated, nearly every other file hand-maintained.

## Matters

- `SKILL.md` renders from `templates/skills/<name>.SKILL.md.tmpl` plus `partials/*.mustache`, for every skill: edit the template and regenerate, in the `rjmurillo/ai-agents` repository. Render map: `templates/AGENTS.md`.
- a skill's scripts, `references/`, `templates/`, and `tests/` directories stay hand-edited here; the build mirrors them into both plugin trees. Exception: `review/scripts/validate_review_marker.py` (rendered from the validation scripts package, binplaced). `review/references/*.md` is hand-edited but sources the PR-quality prompts; regenerate after editing (`build_all` skips it).
- `model:` usually absent; the other valid state is `model: haiku` plus `model-rationale:` (ADR-080). `sonnet` and `opus` need a rationale pricing below the harness default; versioned ids always fail. The local gate warns; `pr-validation.yml` runs `--mode enforce`.
- Size: two blocking ceilings, lines (warn 300, block 500) and bytes (warn 12,288, block 24,576). `size-exception: true` plus an HTML rationale comment (first 40 lines, 200+ chars) declares a justified overage.

## Entry points

- New skill: `skillforge` creates and reviews it.
- Frontmatter: `name` (`^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`, no `--`, max 64, equals the directory name); `description` (5+ words, no `<` or `>`, 1024-char hard limit from the agentskills.io specification); optional `compatibility` (1-500 chars, only for a need beyond python3 and the standard library; never a Python version). Keys are allowlisted; an unlisted key hard-fails. `version` is unenforced at commit, required by `claude-agents.md` MUST-2.
- `## Triggers` H2: 1 to 5 backtick-wrapped phrases (unwrapped counts as zero), no shell metacharacters.
- `## Process` or `### Phase N`, plus one of `## Verification`, `## Success Criteria`, `## Checklist`.
- `validate-skill.py` fails a task skill that lacks one of these sections. For background knowledge (`user-invocable: false`) it only warns.

## Where to look

| Path | Why |
|---|---|
| `<skill>/SKILL.md` | Generated; the contract |

## Skip

- The Copilot CLI mirror and `src/claude/skills/`: both regenerate.

## Constraints

- Cross-harness hook/event/Copilot-artifact change: read `agent-harness-reference` first. In the ai-agents repository, route through `ai-agents-portability-campaign`.
- A retired ADR in a skill's `metadata.adr` fails the `Skill ADR Bindings` ratchet.
- Plugin-root script invocations use the ADR-121 locator that `plugin_run_fix.py --fix` writes, with `python3`, never `uv run python` in a shipped skill; the script stays stdlib-only at import time. `check_plugin_root_interpreter.py` enforces both (issue #5949, `plugin-self-containment.md` MUST-4).
- Skill-script subprocess text capture: `encoding="utf-8", errors="replace"`; count ratchet at baseline.
- 94 of 109 ship to the Copilot CLI plugin. The 14 repo-local `ai-agents-*` skills ship nowhere; `merge-resolver` is excluded from the Copilot mirror only, as repo-specific, and no shipped routing table may point at it.
- Contributor-only skills carry `metadata.distribution: repo-local` in their template (absent means shipped; any other value fails the build). They render to `.claude/skills/<name>/` only, never to `src/claude/skills/` or `src/copilot-cli/skills/`, so a shipped skill must not route to one without saying "in the ai-agents repository". `routing.invoker` may name a repo-local skill if `routing.trigger` and any prose pointer carry that qualifier. `ai-agents-external-claims` ships because `research` runs its script from the plugin root.

## Dangerous assumptions

- `validate_skill_format.py` validates Serena-memory atomic format, not `SKILL.md`. `skillforge` validates `**/SKILL.md` at commit.
- `version` looks top-level-only; five skills nest it under `metadata:`, four with no top-level key, unrejected.
- Colocated tests are a forward-only ratchet, not zero: 55 remain under `<skill>/tests/`; a new `test_*.py`/`*_test.py` there is blocked.

## Dependencies

- Pre-commit: `skillforge` and `skill-size`; colocated-test fires on staged `<skill>/tests/**test*.py`, not `SKILL.md`.
- CI, job `pre-pr-gates`: 10 `Skill*` gates (ADR bindings, template drift, script/markdown/markdown-exec portability, resolver anchoring, contract tests, shell detection, SKIP routing, memory references), plus `Colocated Skill Tests` and `Shipped Skill Routes`.
- CI: passive-compliance and plugin frontmatter self-containment block; description-budget advisory.

## Architecture

- New tests target `tests/skills/<name>/`, in the `rjmurillo/ai-agents` repository.
- Schema authority: `claude-skills.md` under the steering docs in the `rjmurillo/ai-agents` repository; `claude-agents.md` MUST-2 binds it. Creation criteria: `SKILL-CREATION-CRITERIA.md`, `SKILL-AUTHORING.md`.

## Commands

Repository-only gates, run from the `rjmurillo/ai-agents` root: `skill_size.py --staged-only --ci`, `check_colocated_skill_tests.py --staged-only`, and `pre_pr.py`, all in the validation scripts package.
