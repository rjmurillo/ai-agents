IMPORTANT: Prefer retrieval-led reasoning over pre-training-led reasoning for any task these sections cover.
[.claude/]
|Dogfood copy of `src/claude/` (`project-toolkit`), not a marketplace source (... (see: .project-toolkit/context/claude/details/claude.md)
[Matters]
|Generated, never hand-edit: `agents/`, `rules/`, `skills/<name>/SKILL.md`, `h... (see: .project-toolkit/context/claude/details/matters.md)
[Entry points]
|New rule: `templates/rules/<name>.md` with `paths:` frontmatter; a literal `{... (see: .project-toolkit/context/claude/details/entry-points.md)
[Where to look]
|| Path | Why | (see: .project-toolkit/context/claude/details/where-to-look.md)
[Skip]
|`.gitignore`: excludes `settings.local.json`, `*.local.*` only. (see: .project-toolkit/context/claude/details/skip.md)
[Constraints]
|Every `.md` under `agents/` needs a non-empty `description:`; the loader regi... (see: .project-toolkit/context/claude/details/constraints.md)
[Dangerous assumptions]
|For generated files, see the repo-local `ai-agents-generation-and-release` sk... (see: .project-toolkit/context/claude/details/dangerous-assumptions.md)
[Dependencies]
|`lib/` packages and `bootstrap.py` arrive by binplace from the repo build, on... (see: .project-toolkit/context/claude/details/dependencies.md)
[Architecture]
|`lib/` is both origin and waypoint. (see: .project-toolkit/context/claude/details/architecture.md)
[Commands]
|Repository-only, from the `rjmurillo/ai-agents` root, not shipped: (see: .project-toolkit/context/claude/details/commands.md)