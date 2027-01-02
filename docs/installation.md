# Installation Guide

This guide covers native marketplace installation for the AI Agents system.

## Prerequisites

You need one of these AI coding tools:

- Claude Code CLI
- GitHub Copilot CLI
- VS Code with GitHub Copilot Chat
- Visual Studio 2022/2026 with GitHub Copilot Chat

For development work on this repository, see [CONTRIBUTING.md](../CONTRIBUTING.md#prerequisites) for Python, uv, and test setup.

The monthly API credits included with Claude Max plans don't cover Claude Code ([Anthropic Help Center](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-and-team-plans)). See [COST-GOVERNANCE.md](COST-GOVERNANCE.md#claude-max-monthly-api-credits) for how the credits apply to this repository's workflows.

## Fastest Start

Use the built-in marketplace support in the CLI you are actually running.

### Claude Code

Run this inside Claude Code:

```text
/plugin marketplace add rjmurillo/ai-agents
/plugin install project-toolkit@ai-agents
```

That installs the full Claude toolkit from `.claude-plugin/marketplace.json`.

### GitHub Copilot CLI

Run this inside Copilot CLI:

```text
/plugin marketplace add rjmurillo/ai-agents
/plugin install project-toolkit@ai-agents
```

The same flow also works from a regular shell with the `copilot` prefix:

```bash
copilot plugin marketplace add rjmurillo/ai-agents
copilot plugin install project-toolkit@ai-agents
```

Copilot CLI resolves this repository through `.github/plugin/marketplace.json`.

### VS Code and Visual Studio

Repository-level agents work automatically when the repository contains `.github/agents/` and `.github/copilot-instructions.md`.

Usage examples in Copilot Chat:

```text
@orchestrator Help me implement a feature
@analyst Review this code for issues
```

### Other hosts

Seven more hosts have an install route. The [install training page](training/install-on-every-host.md) has a section for each, with a check that shows the toolkit loaded, plus update, stale-install, and uninstall steps:

- [Codex](training/install-on-every-host.md#install-on-codex)
- [Cursor](training/install-on-every-host.md#install-on-cursor) (experimental)
- [Grok Build](training/install-on-every-host.md#install-on-grok-build)
- [Pi](training/install-on-every-host.md#install-on-pi)
- [Hermes](training/install-on-every-host.md#install-on-hermes)
- [Muse personal agent](training/install-on-every-host.md#install-on-muse) (experimental)
- [Muse Code](training/install-on-every-host.md#install-on-muse-code) (experimental)

The same page compares every host, including Claude Code, Copilot CLI, and VS Code. Its [host tiers](training/install-on-every-host.md#host-tiers) table says which hosts a CI job checks. An experimental host has no CI job.

## Component-Level Installation

If you want a partial install instead of the full toolkit, use the marketplace commands below.

### Claude Code

Register the marketplace once if you want explicit component installs instead of the full install above:

```text
/plugin marketplace add rjmurillo/ai-agents
```

| Component | Install Command | What You Get |
|-----------|----------------|--------------|
| Project toolkit | `/plugin install project-toolkit@ai-agents` | Agents and reusable skills from `src/claude/`. Every shipped skill carries the always-on rules, because Claude Code plugins load no rule files (ADR-130) |

### GitHub Copilot CLI

Register the marketplace once:

```text
/plugin marketplace add rjmurillo/ai-agents
```

| Component | Install Command | What You Get |
|-----------|----------------|--------------|
| Copilot full toolkit | `/plugin install project-toolkit@ai-agents` | Agents and skills from `src/copilot-cli/` |

## Installation Paths

### Repository Installation Paths

| Platform | Agent Files | Instructions File |
|----------|-------------|-------------------|
| Claude Code | `.claude/agents/` | `CLAUDE.md` |
| Copilot CLI | `.github/agents/` | `.github/copilot-instructions.md` |
| VS Code | `.github/agents/` | `.github/copilot-instructions.md` |
| Visual Studio 2022/2026 | `.github/agents/` | `.github/copilot-instructions.md` |

### Visual Studio 2022/2026 Notes

Visual Studio 2022 (version 17.14+) and Visual Studio 2026 support GitHub Copilot agent mode using the same `.github/agents/*.agent.md` format as VS Code. Repository-level agents work automatically when you open a solution in a repository containing `.github/agents/`.

Requirements:

- Visual Studio 2022 version 17.14 or later, or Visual Studio 2026
- GitHub Copilot subscription
- "Enable project specific .NET instructions" feature enabled

## Skills

Claude skills ship as part of `project-toolkit`.

Skills live in `.claude/skills/` in the repository and install into Claude's runtime layout with the rest of the Claude toolkit. The `SKILL.md` file requires YAML frontmatter with `name`, `version`, and `description` fields, per `.agents/steering/claude-skills.md`. The `name` field must match the skill directory name exactly, including case.

Skill directory layout:

```text
.claude/skills/{skill-name}/
  SKILL.md       # Required: YAML frontmatter + prompt content
  scripts/       # Optional: Python or PowerShell automation
  tests/         # Optional: Unit and integration tests
  modules/       # Optional: PowerShell modules
```

To validate the repository copy of the skills structure:

```bash
uv run python scripts/validate_skill_installation.py
uv run python scripts/validate_skill_installation.py --verbose
```

### Optional skill packs

Some skills ship as optional packs: excluded from a default `ai-agents init` and
installed only on request with `--pack`.

```bash
npx @rjmurillo/ai-agents init --pack business
```

The `@rjmurillo/ai-agents` package is not on npm yet, so this command fails today.
The [marketplace install](#fastest-start) already includes `business-strategy`.

| Pack | Installs | Purpose |
|------|----------|---------|
| `business` | `business-strategy` | Customer discovery, positioning, pricing, sales, and growth frameworks |

`--pack` is repeatable and accepts comma-separated values (`--pack business` or
`--pack a,b`). An unknown pack name fails with the list of available packs.

## GitHub MCP prerequisite

The `github` and `pr` skills and agents such as `analyst`, `failure-analyst` and `failure-mode-judge`
use `mcp__github__*` tools. The plugin does not provide the server behind them. Claude Code has no
built-in `github` MCP server, and this repository's `.mcp.json` registers only
`serena`.

An agent's `tools:` list only filters tools that a connected server supplies.
With no server named `github`, Claude Code drops the `mcp__github__*` names
without an error. The agent still runs, on its other tools. Measured on
2026-10-11 with `claude -p --agent analyst` and no `github` server: the init
event listed only MCP tools from the servers registered then, plus `Read`,
`Glob`, and `Grep`.

The plugin cannot close this gap for you. A plugin-bundled server is named
`mcp__plugin_<plugin>_<server>__<tool>`, which never matches `mcp__github__`.
The `mcpServers` agent field is ignored for plugin agents. Add the server
yourself, named exactly `github`, at user scope:

```bash
claude mcp add --scope user --transport http github \
  https://api.githubcopilot.com/mcp/ \
  --header "Authorization: Bearer $GITHUB_PAT"
```

For `analyst`, `failure-analyst` and `failure-mode-judge`, the [default toolsets](https://github.com/github/github-mcp-server/blob/v2.3.0/README.md#default-toolset)
omit Actions. Add `--header "X-MCP-Toolsets: default,actions"` and
`--header "X-MCP-Readonly: true"` to the command above for a read-only setup.
Grant the token read access to Actions and Contents on the selected repository.
Confirm that `actions_list`, `actions_get`, `get_job_logs` and `get_file_contents`
are available. The smoke test below checks file access only.

Use a fine-grained token with read-only access to the repositories you
review. The shell expands `$GITHUB_PAT` before `claude` starts, so the token
appears in that process's arguments and Claude Code stores the expanded value
in your user-scope configuration (`~/.claude.json`). Do not run the command on
a shared host, and rotate the token if the file leaves your machine. Confirm the
server is connected with `claude mcp list`. To prove a real call works, run:

```bash
RUN_CLI_E2E=1 uv run pytest tests/e2e/test_plugin_load_smoke.py \
  -k live_github_mcp_read -v
```

The test skips, and says so, when no connected `github` server exists. Without
the server, the `github` skill scripts under `.claude/skills/github/scripts/`
(backed by `gh`) cover the same operations. Claude Code sources:
[MCP](https://code.claude.com/docs/en/mcp) and
[subagents](https://code.claude.com/docs/en/sub-agents).

## Token cost settings (Claude Code)

Two Claude Code settings change how many tokens a session uses. The plugin
does not set them for you: the plugin manifest has no field for them. Put them
in your own `~/.claude/settings.json`, or in a project `.claude/settings.json`.

| Setting | What it does | Default | Example |
|---------|--------------|---------|---------|
| `bashOutputMaxChars` | Caps the characters of successful Bash or PowerShell output that go into the conversation. Longer output goes to a file, and Claude gets a preview and the path. Claude Code clamps the value to 4,000 to 128,000. Needs v2.1.261 or later. | 30,000 | 4,000 |
| `autoCompactWindow` | Sets the context size, in tokens, at which Claude Code compacts the conversation. The value must be 100,000 or more. | A window tuned for each model | 300,000 |

```json
{
  "bashOutputMaxChars": 4000,
  "autoCompactWindow": 300000
}
```

This repository's `.claude/settings.json` sets `bashOutputMaxChars` to 4,000.
The 300,000 window is an example only. Pick values that fit your work. A low
output cap saves tokens on each command whose output passes the cap. Claude
reads the saved file when it needs the full output. Claude Code sources:
[`bashOutputMaxChars`](https://code.claude.com/docs/en/settings-reference#bashoutputmaxchars),
[`autoCompactWindow`](https://code.claude.com/docs/en/settings-reference#autocompactwindow),
and the [plugin manifest fields](https://code.claude.com/docs/en/plugins/manifest-reference#fields).

### Lean profile (opt-in)

The full plugin is the default install (ADR-064, amendment 2026-12-15). The
lean profile is for evaluations and for users who start each skill by name.
Read the limit below before you install it: in the measured runs of the lean
profile, Claude Code refused most of the `Skill` calls that one skill made to
start another. The refusal is not certain, and the counts are below.

The full plugin lists every skill and every agent to the model on each
request. At `9855c58d7d` (2026-12-15, Claude Code 2.1.346,
`claude-sonnet-5-5`, median of 3 runs) the full plugin added 6,389 prompt
tokens to each request. The lean profile is a local copy of the plugin in
which every skill sets `disable-model-invocation: true`. Claude Code then
leaves the skills out of the model's listing. The same measure gave 2,437
added tokens per request. So the skill entries add about 3,952 of the 6,389
tokens, and the rest of the plugin, which includes the agent entries, adds
the other 2,437. No run measured the agent entries alone.
At `9855c58d7d` (2026-12-15) the plugin holds 65 skills and 20 agents.

The build script is in this repository and is not part of the installed
plugin. Run these commands from the root of a clone of this repository, with
`uv` installed (see Prerequisites).

```bash
uv run python scripts/build_lean_plugin.py --out ~/ai-agents-lean &&
  claude plugin marketplace add ~/ai-agents-lean &&
  claude plugin install project-toolkit@ai-agents-lean
```

Each command runs only when the one before it exits 0. The build exits 2 when
`~/ai-agents-lean` is not empty, so the commands never register an older copy.

What changes:

- Every skill stays installed. You start a skill with `/project-toolkit:<skill>`.
- Expect Claude Code to refuse a `Skill` tool call for a toolkit skill when
  your message does not hold the slash name of that skill. The measured runs
  are below. Some steps start another skill that way, so in the lean profile
  you start those skills yourself.
  Examples: the `ship` security check (`security-scan`), the `build`
  `pre-mortem` and `test` steps and its exit gates (`code-qualities-assessment`,
  `review`, `technical-writing`, `orphan-ref-validator`), the `spec` steps that start
  `adr-generator` and then `adr-review`, the `review` local axes, and the
  `architect` agent step that starts `adr-review`.
- The list comes from `grep -rl 'Skill(skill=' src/claude`.
  At `9855c58d7d` (2026-12-15) it finds 11 files. 9 of them hold a call step and 2 hold the
  string only in a comment. The call steps name 25 skills.
- The refusal tells the model not to do the work another way. No run measured
  what the model does after a refusal. The text for `security-scan` on
  Claude Code 2.1.346 (2026-12-15), with `[...]` in place of each long dash in
  the host text:

  ```text
  Skill project-toolkit:security-scan cannot be used with Skill tool due to
  disable-model-invocation. Ask the user to run /project-toolkit:security-scan
  themselves [...] it cannot be invoked via the Skill tool. Do not replicate
  this skill's workflow by other means [...] it is reserved for explicit user
  invocation.
  ```

- The same refusal comes in the middle of a longer skill. In one
  `/project-toolkit:test` run on 2026-12-15, on a lean copy built from
  `e5aa2497f9` (2026-12-14), the model made 6 `Skill` calls and Claude Code
  refused all 6. In one other run on 2026-12-15 the user's message held
  `/project-toolkit:security-scan`, and Claude Code accepted the `Skill` call
  for that skill. In a third run the message held `project-toolkit:security-scan`
  with no leading slash, and Claude Code refused the call.
- The refusal is not certain. The two runs of the workflow value harness (W2, PR 8146, open and not merged on 2026-12-18, head `ba2e25bb6e` of 2026-12-15) report 14 of 15 and 5 of 6 such calls refused on the lean arm, and 1 accepted in each run.
  The cause of the accepted call is not known for either run.
  In run 2 the lean `test` runs made no `Skill` call, and 2 of the 3 runs opened a skill file directly (`dx-review` in both, `orphan-ref-validator` in one), at the same head `ba2e25bb6e` (2026-12-15). The refusal counts do not cover a direct file read.
- A step that needs a refused skill is not done until that skill runs. For
  `build`, the task stays incomplete until each exit gate passes. Start each
  refused skill yourself in the same session, then ask Claude to continue
  the step. If you cannot run a gate, the task stays incomplete.
- Agents and the plugin name do not change. In the hook files, the reinstall
  hint names `project-toolkit@ai-agents-lean`.

Install the lean profile or the full plugin, not both. The copy does not
update itself, and no check compares it with the repository. To refresh it
after you update the repository:

```bash
B=~/ai-agents-lean.$(date +%Y%m%d%H%M%S)
uv run python scripts/build_lean_plugin.py --out ~/ai-agents-lean.new &&
  [ ! -e "$B" ] &&
  mv ~/ai-agents-lean "$B" &&
  { mv ~/ai-agents-lean.new ~/ai-agents-lean || { mv "$B" ~/ai-agents-lean; false; }; } &&
  claude plugin marketplace update ai-agents-lean &&
  claude plugin update project-toolkit@ai-agents-lean
```

Each command runs only when the one before it exits 0. The `[ ! -e "$B" ]`
test stops the block when the backup name is already in use, so the first
`mv` never moves the copy into an existing folder. If the build fails,
the installed copy stays as it was. If the second `mv` fails, the block tries
to move the old copy back and then stops. On success, the old copy stays in
the timestamped backup folder. The build also exits 2 when
`~/ai-agents-lean.new` is not empty, for example after an earlier build that
was not moved into place. Move that folder aside before you try again. Then
restart Claude Code. Evidence:
`evals/reports/packaging-options-2026-12-15/report.md` for the numbers and the
refusal above, and
`evals/reports/lean-profile-cost-parity-2026-12-07/design.md` for the design
of the lean profile.

Run one refresh at a time, from the build to the last `claude plugin update`.
A second refresh that starts before the first one ends can move
`~/ai-agents-lean` while the first one updates from it.

If the block stops, check which copy is in place before you try again:

1. Run `ls -d ~/ai-agents-lean ~/ai-agents-lean.*` to find the folders.
2. If `~/ai-agents-lean` is missing, move the newest backup folder back to
   `~/ai-agents-lean`.
3. If a `claude plugin` command failed after the swap, the new copy is in
   place. Run the two `claude plugin` commands again. To go back to the old
   copy, move `~/ai-agents-lean` aside, move the backup folder to
   `~/ai-agents-lean`, and run the two commands.

## Uninstallation

Use your tool's native uninstall support.

### Claude Code

```text
/plugin uninstall project-toolkit@ai-agents
```

### GitHub Copilot CLI

```text
/plugin uninstall project-toolkit@ai-agents
```

## Troubleshooting

### Claude Code

- Restart Claude Code after install so the new agents and skills load.
- If `/plugin` is not recognized, update Claude Code to a build that supports plugin marketplaces.

### GitHub Copilot CLI

- If `/plugin` is not recognized, update Copilot CLI to a recent stable release.
- If install fails with "No plugin.json found in repository", add the marketplace first with `/plugin marketplace add rjmurillo/ai-agents`.
- No restart is needed after Copilot installation.

### VS Code / Visual Studio

- Restart the IDE or reload the window if newly added repository agents do not appear.
- Repository-level agent loading is the supported path described in `.github/copilot-instructions.md`.

### Verify Installation

Claude Code:

```text
Task(subagent_type="analyst", prompt="Hello, are you available?")
```

VS Code / Visual Studio:

```text
@orchestrator Hello, are you available?
```

Copilot CLI:

```bash
copilot plugin list
copilot --agent analyst --prompt "Hello, are you available?"
```

The Copilot plugin list should include whichever package you installed, such as `project-toolkit@ai-agents`.

### Security Scanning (Recommended for contributors)

For local security scanning before push, install semgrep:

```bash
python3 scripts/install_semgrep.py
```

Or install manually:

```bash
pip install semgrep
```

The Lefthook pre-push jobs in `lefthook.yml` check refs, policy, and types
for matching changed files. They do not run Semgrep: CI does. Run
`uv run python scripts/validation/git_hook_policy.py semgrep-range --base origin/main`
for the same scan on demand.

### Worktrunk Setup (Optional)

For parallel agent workflows using git worktrees, install Worktrunk:

Homebrew:

```bash
brew install max-sixty/worktrunk/wt && wt config shell install
```

Cargo:

```bash
cargo install worktrunk && wt config shell install
```

Claude Code plugin:

```bash
claude plugin marketplace add max-sixty/worktrunk
claude plugin install worktrunk@worktrunk
```

The repository includes `.config/wt.toml` with lifecycle hooks that configure git hooks automatically on worktree creation, copy dependencies from the main worktree, and run markdown linting before merge.
