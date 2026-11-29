# Review local-only skill axes

Axis 1 invocation (axes 2 to 4 stay in SKILL.md because the contract tests read them there):

- local axis 1: Invoke `python3 <assess.py> --target . --changed-only --base "origin/$BASE_BRANCH" --format json` through `Skill(skill="code-qualities-assessment")`. Review generated files through their sources. For rules, skills, agents, or abstractions, see `references/executable-nl-artifacts.md` in that skill.
