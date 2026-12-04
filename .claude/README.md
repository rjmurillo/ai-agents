# .claude/

Dogfood copy of `src/claude/` (`project-toolkit`), not a marketplace source (ADR-109 B6); `agents/*` and shipped `skills/*` are symlinks into it (ADR-119); `hooks/`, `skills/` have own guides.

## Matters

- Generated, never hand-edit: `agents/`, `rules/`, `skills/<name>/SKILL.md`, `hooks/`, `settings.json`, `lib/` packages plus `lib/bootstrap.py`. Sources: `templates/` and the `scripts/` packages of `rjmurillo/ai-agents`.
- Hand-maintained here: `lib/` (mixed, see next line), `AGENTS.md`, this guide, the two doc files under `hooks/` (`AGENTS.md`, `PostToolUse/README.md`), repo-local skills' non-`SKILL.md` files. No manifest: `.claude-plugin/plugin.json` was deleted at B6.
- `lib/` mixed: packages, `bootstrap.py`, `paths.py`, `ptk_run.py` link into `src/claude/lib/` (ADR-119). Edit packages and `bootstrap.py` in `scripts/<pkg>/`, the other two in `src/claude/lib/`. Dispatch modules (`claude_hook_dispatch.py`, siblings) are real files edited here; copy edits to `src/claude/lib/` by hand.

## Entry points

- New rule: `templates/rules/<name>.md` with `paths:` frontmatter; a literal `{{` is written `\{{`. Needs an activation scenario or its id in the pre-PR `Rule Activation Coverage` baseline. Language-universal scope is budget-gated, not blocked: pre-PR `Instruction Budget (always-on)`.
- Always-on rules use `paths: ["**"]` and `priority: critical`: `rules/core.md`, `rules/universal.md`. `builder-ethos.md`, `voice.md`: skill authoring only. Keep membership aligned with `skills/context-optimizer/references/model-context-doctrine.md`. The pre-PR `Always-on Corpus Claims` gate checks that membership.
- `settings.json` renders from `templates/hooks/settings.tmpl`, no plugin-tree hop: `hooks` wires five session-boundary events (`SessionStart`, `UserPromptSubmit`, `Stop`, `SessionEnd`, `PreCompact`); `permissions`, `env`, `enabledPlugins` are separate top-level keys; `enabledPlugins` pins `project-toolkit@ai-agents` to `false` (JSON `false` only) so this checkout does not load its own plugin twice.

## Where to look

| Path | Why |
|---|---|
| `rules/*.md` | Shipped: links to `src/claude/rules/`. Repo-only (scope internal end to end): real files `rule_templates.py` renders here (ADR-119) |
| `AGENTS.md` | Claude Code loads `.claude/AGENTS.md` at session start in `claude-md-and-agents-md` mode, and in the default mode when no CLAUDE.md exists in cwd or an ancestor. Keep it small |

## Skip

- `.gitignore`: excludes `settings.local.json`, `*.local.*` only.

## Constraints

- Every `.md` under `agents/` needs a non-empty `description:`; the loader registers any file there as a subagent regardless. Pre-PR `Agent Tree Frontmatter (.claude/agents)` fails on a miss, no allowlist. Fix the template, never here.
- Adding a per-call event (`PreToolUse`, `PostToolUse`, `PermissionRequest`, `PostToolUseFailure`): clear every MUST in `rule-tool-use-hook-bar.md` (`skillforge` skill). The five session-boundary entries are outside it.

## Dangerous assumptions

- For generated files, see the repo-local `ai-agents-generation-and-release` skill's `references/rule-generated-artifacts.md`.
- "A hook wired in `settings.json` ships to plugin consumers" is false; see `.claude/hooks/AGENTS.md`.
- "This guide loads every session" is false. Claude Code auto-loads `AGENTS.md` and `.claude/AGENTS.md`, not `README.md`, so this guide stays on demand and outside the passive budget.

## Dependencies

- `lib/` packages and `bootstrap.py` arrive by binplace from the repo build, one command, no separate sync step (ADR-109 B5); a hand edit here reds pre-PR `Generated Artifact Staleness`.

## Architecture

- `lib/` is both origin and waypoint.

## Commands

Repository-only, from the `rjmurillo/ai-agents` root, not shipped:

```bash
# paths: only, never applyTo:/globs:/alwaysApply:.
uv run python scripts/validation/check_rule_scope_keys.py
uv run python scripts/validation/check_agent_tree_frontmatter.py
uv run python scripts/validation/pre_pr.py
```
