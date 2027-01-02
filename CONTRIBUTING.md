# Contributing to AI Agent System

<!-- # taste-lint: ignore file-size -->
<!-- Long-form contributor guide; prose docs are not split into modules. -->

Thank you for your interest in contributing to this project. This guide explains how to contribute effectively, with special attention to the agent template system.

## Table of Contents

- [Getting Started](#getting-started)
- [Git Configuration](#git-configuration)
- [Agent Template System](#agent-template-system)
- [How to Modify an Agent](#how-to-modify-an-agent)
- [How to Add a New Agent](#how-to-add-a-new-agent)
- [Validating Prompt, Skill, and Agent Changes (ADR-057)](#validating-prompt-skill-and-agent-changes-adr-057)
- [Platform Configuration](#platform-configuration)
- [Pre-Commit Hooks](#pre-commit-hooks)
- [Pre-Push Hooks](#pre-push-hooks)
- [Session Protocol](#session-protocol)
- [Running Tests](#running-tests)
- [Copilot CLI Version Management](#copilot-cli-version-management)
- [Pull Request Guidelines](#pull-request-guidelines)
- [Third-Party License Attribution](#third-party-license-attribution)
- [Security Scanning](#security-scanning)

## Getting Started

### Prerequisites

**Required Versions:**

- **Python 3.14.x** (primary scripting language per ADR-042)
- **UV** (Python package manager, see [installation](https://docs.astral.sh/uv/getting-started/installation/))
- **Node.js LTS and npm** (required for the locked copy/paste detector)
- **PowerShell 7.5+** (`pwsh`, used by some pytest tests)

If `pwsh` is a .NET global tool (`~/.dotnet/tools/pwsh`), export `DOTNET_ROOT`
where non-interactive shells read it. Hooks and agent shells are not interactive,
so `~/.zshrc` and `~/.bashrc` miss them. For zsh, add this line to `~/.zshenv`:

```bash
export DOTNET_ROOT="$HOME/.dotnet"
```

Check it with `env -u DOTNET_ROOT zsh -c 'pwsh -NoProfile -c 1'; echo $?`, which must
print `0`. The `env -u` matters: a plain `zsh -c` from a terminal inherits the value.
Without it the pwsh tests fail with `You must install or update .NET`. See
[the hook failure runbook](docs/runbooks/local-hook-failure.md) for measured cases.

### Setup Steps

**One command.** From a fresh clone, this installs locked Python and Node tools,
Git hooks, then runs a quick test to prove the setup works:

```bash
uv sync --frozen --extra dev && uv sync --frozen --project scripts/ci/anti_slop_rules && npm ci --ignore-scripts && npm ci --prefix scripts/ci/anti_slop_ts --ignore-scripts && uv run --frozen lefthook install --reset-hooks-path && uv run --frozen lefthook check-install && git config blame.ignoreRevsFile .git-blame-ignore-revs && uv run --frozen pytest tests/test_workspace_limits.py -q
```

It covers steps 4, 5, 7, and 8 below. Step 6 (Git configuration) stays manual.

**Claude Code instructions.** This repository keeps its instructions in
`AGENTS.md` only (measured on Claude Code 2.1.336). In the default
`instructionFiles` mode, Claude Code skips every `AGENTS.md` when a `CLAUDE.md`,
`.claude/CLAUDE.md`, or `CLAUDE.local.md` exists in the working directory or
any ancestor. That includes `~/.claude/CLAUDE.md` when `CLAUDE_CONFIG_DIR` is not
`~/.claude`, and a `CLAUDE.md` in a parent such as `~/src/`. The mode
`claude-md` never loads `AGENTS.md`. If any of these applies to you, set
`pluginConfigs` > `cc-plugin-agents-md@builtin` > `options.instructionFiles` to
`claude-md-and-agents-md` in your user settings. Project settings cannot set
this. The always-on `.claude/rules/` files load in every mode.

1. Fork the repository
2. Clone your fork locally
3. **Install Python 3.14.x, UV, and Node.js LTS with npm** (see Prerequisites above)
4. **Set up Python environment**: `uv sync --frozen --extra dev` (creates `.venv` from `uv.lock` without re-resolving it) and `uv sync --frozen --project scripts/ci/anti_slop_rules` for the isolated SlopCodeBench analyzer. This matches the locked environments the quality gates use. On managed containers, `scripts/bootstrap-vm.sh` runs the root environment setup, the isolated analyzer sync, and both Node installs from step 5 automatically, but only when the session opens in this checkout. If it opened in a parent folder, or `uv` prints `No interpreter found for Python <version>`, run `bash scripts/bootstrap-vm.sh --repo-only`. It replaces an outdated uv, builds `.venv`, installs the locked Node and analyzer packages, and installs the Git hooks without touching system packages.
5. **Install locked Node tools**: `npm ci --ignore-scripts` and `npm ci --prefix scripts/ci/anti_slop_ts --ignore-scripts`. These install jscpd and the TypeScript anti-slop linter without lifecycle scripts. Tests and pre-PR validation require them.
6. Configure Git for cross-platform development (see [Git Configuration](#git-configuration) below)
7. Install Git hooks: `uv run --frozen lefthook install --reset-hooks-path`, then verify with `uv run --frozen lefthook check-install`
8. Hide the bulk format commit from blame: `git config blame.ignoreRevsFile .git-blame-ignore-revs`
9. Make your changes following the guidelines below
10. Submit a pull request

**Open in dev container:** `.devcontainer/devcontainer.json` covers steps 3 and 7 and the root Python environment in step 4; the remaining setup stays manual. It installs Python 3.14, uv, Node 26, PowerShell 7.5, and the GitHub CLI, then runs the `uv sync` and Lefthook commands above. Run the isolated Python sync in step 4 and both Node install commands in step 5 after opening the container. It does not run the `tests/test_workspace_limits.py` check from the one command, so run that once to prove the environment. Use VS Code "Reopen in Container" or `devcontainer up --workspace-folder .`. Open a normal clone, not a git worktree: a worktree's `.git` file points outside the container mount, so the Lefthook install exits 128. Each feature reference carries a sha256 digest, so integrity is verified on every client without an extra flag. Add `--frozen-lockfile` to also check the committed `devcontainer-lock.json` against the config. If you change a feature, run `devcontainer upgrade --workspace-folder .` and commit both files.

**After setup, quality gates are automated.** Pre-commit hooks run ruff (Python) and markdownlint on staged files. The pre-push hook runs ref guards and type checks on the changed files. The CI job `pre-pr-gates` runs the pre-PR gates. CI (`pytest.yml`, required `Run Python Tests`) runs the full pytest suite and whole-tree zero-collection check unconditionally on every push to `main`, pull request, and merge-queue event; run targeted `uv run --frozen pytest <paths>` locally when changing code or tests.

### Duplication and dependency checks

Install the locked copy/paste detector with `npm ci --ignore-scripts`.
Python development dependencies include the locked `deptry` scanner.
Pre-PR validation runs these checks, as do their dedicated CI workflows:

```bash
uv run --frozen python scripts/validation/check_duplicate_code.py --base-ref origin/main
uv run --isolated --frozen --extra dev --extra eval python scripts/validation/check_unused_dependencies.py
uv run --frozen --extra dev python scripts/validation/check_dependency_drift.py
```

The [duplication guide](docs/duplicate-code-detection.md) explains the shrink-only baseline.
Dependency exemptions require named packages, reasons, and evidence in
`.github/dependency-hygiene/policy.toml`.
Keep intentional library compatibility floors separate from development-tool versions.
Unused exemptions fail validation.

### Dogfood the shipped Copilot base

Copilot CLI runs plugin hooks from an installed plugin directory, not from your
checkout. By default that directory holds a published copy of `project-toolkit`,
so a local checkout does not exercise the hooks it ships to customers. A broken
hook can then reach customers before anyone here notices (see issue #3247).

To run the exact hooks, skills, and agents you ship, copy your working tree over
the installed plugin (the same way the marketplace install puts it there):

```bash
# Copy src/copilot-cli over ~/.copilot/installed-plugins/ai-agents/project-toolkit
python3 scripts/dev/dogfood_copilot_plugin.py --install

# Confirm the current state (flags a stale copy)
python3 scripts/dev/dogfood_copilot_plugin.py --status

# Restore the published copy
python3 scripts/dev/dogfood_copilot_plugin.py --uninstall
```

Re-run `--install` after editing `src/copilot-cli` to refresh the copy; the new
hooks load on your next Copilot session. The prior installed copy is backed up
once and restored by `--uninstall`. Set `COPILOT_HOME` to target a Copilot home
other than `~/.copilot` (the install path follows it). This provides the dogfood
install from ADR-083 decision item 3, copy-only on every platform; the ADR's
platform-split wording is being reconciled in #3252. Refs #3222.

## Git Configuration

This repository enforces LF line endings for all files via `.gitattributes` to prevent cross-platform issues. To ensure smooth collaboration, configure your Git client based on your operating system:

### Windows

```bash
git config --global core.autocrlf true
```

**What this does:**

- **On checkout:** Git converts LF → CRLF for your text editors (Windows native)
- **On commit:** Git converts CRLF → LF for the repository
- **Result:** Repository always has LF, your editor always shows CRLF

### Linux/macOS

```bash
git config --global core.autocrlf input
```

**What this does:**

- **On checkout:** Git leaves LF as-is (Unix native)
- **On commit:** Git converts any CRLF → LF for the repository
- **Result:** Repository always has LF, your editor always shows LF

### Why This Matters

**Problem without proper configuration:**

- YAML frontmatter in agent files fails to parse with CRLF line endings
- GitHub Copilot CLI shows "Unexpected scalar at node end" errors
- Git diffs show entire files changed due to line ending differences
- Collaboration becomes difficult when contributors use different platforms

**Solution:**

- `.gitattributes` enforces LF in the repository (`* text=auto eol=lf`)
- `core.autocrlf` gives you native line endings in your working directory
- Together, they ensure consistency without sacrificing developer experience

**References:**

- [GitHub Copilot CLI Issue #694](https://github.com/github/copilot-cli/issues/694)
- [GitHub Copilot CLI Issue #673](https://github.com/github/copilot-cli/issues/673)
- [Issue #896](https://github.com/rjmurillo/ai-agents/issues/896)

## Agent Template System

This project uses a **template-based generation system** to maintain agent definitions across multiple platforms (VS Code, Copilot CLI). This ensures consistency while allowing platform-specific customizations.

> **Note:** ADR-108 and ADR-109 extended this same template-owned-generated-output
> pattern past agents. Skills, rules, and (since ADR-109 B4) hooks and
> `.claude/settings.json` are ALSO generated from a `templates/<class>/`
> source, not hand-maintained, even though this section (predating that
> extension) describes only agents. `.agents/governance/GENERATOR-FILES.md`
> is the current, authoritative inventory of every generator and its
> source/output pair; read it before editing anything under `.claude/hooks/`,
> `src/claude/`, or `.claude/settings.json`.

### Architecture Overview

```text
templates/
  agents/                    # Shared agent definitions (SOURCE OF TRUTH)
    analyst.shared.md
    implementer.shared.md
    orchestrator.shared.md
    ...
  platforms/                 # Platform-specific configurations
    vscode.yaml
    copilot-cli.yaml

src/
  vs-code-agents/           # GENERATED - Do not edit directly
    analyst.agent.md
    implementer.agent.md
    ...
  copilot-cli/              # GENERATED - Do not edit directly
    analyst.agent.md
    implementer.agent.md
    ...
```

### Key Concepts

| Component | Location | Purpose |
|-----------|----------|---------|
| Shared Templates | `templates/agents/*.shared.md` | Single source of truth for agent behavior |
| Platform Configs | `templates/platforms/*.yaml` | Platform-specific settings (model, tools, syntax) |
| Generated Files | `src/vs-code-agents/`, `src/copilot-cli/` | Output files used by each platform |

## How to Modify an Agent

To change an existing agent's behavior, follow these steps:

### Step 1: Edit the Shared Template

Edit the source file in `templates/agents/`:

```bash
# Example: Modify the analyst agent
code templates/agents/analyst.shared.md
```

### Step 2: Regenerate Platform Files

Run the generation script:

```bash
uv run python build/generate_agents.py
```

### Step 3: Verify the Changes

Check that generated files look correct:

```bash
# Preview what would be generated without writing
uv run python build/generate_agents.py --what-if

# Verify generated files match templates
uv run python build/generate_agents.py --validate
```

### Step 4: Commit Both Files

Always commit the template AND generated files together:

```bash
git add templates/agents/analyst.shared.md
git add src/vs-code-agents/analyst.agent.md
git add src/copilot-cli/agents/analyst.agent.md
git commit -m "feat(analyst): add new research capability"
```

## How to Add a New Agent

### Step 1: Create the Shared Template

Create a new file in `templates/agents/` with the `.shared.md` extension:

```bash
# Example: Create a new "reviewer" agent
code templates/agents/reviewer.shared.md
```

### Step 2: Define the Template Structure

Use this template structure (see existing agents in `templates/agents/` for examples):

**Required Frontmatter:**

```yaml
---
description: Brief description of the agent's purpose
argument-hint: Describe the input expected from the user
tools_vscode:
  - vscode
  - read
  - search
  - serena/*
tools_copilot:
  - shell
  - read
  - edit
  - search
  - agent
  - serena/*
---
```

> **Note:** Use block-style YAML arrays (hyphen-bulleted) for cross-platform compatibility. Inline array syntax `['tool1', 'tool2']` fails on GitHub Copilot CLI with CRLF line endings.

**Required Sections:**

- `# Agent Name` - The agent's display name
- `## Core Identity` - Role description
- `## Core Mission` - Primary objective
- `## Key Responsibilities` - Numbered list of responsibilities
- `## Constraints` - What the agent should NOT do
- `## Memory Protocol` - How to use the `memory` skill and Serena
- `## Output Format` - Expected outputs
- `## Handoff Protocol` - When/how to hand off to other agents

See `templates/agents/analyst.shared.md` for a complete example.

### Step 3: Configure Platform-Specific Tools

In the frontmatter, define tools for each platform:

- `tools_vscode`: Tools available in VS Code / GitHub Copilot
- `tools_copilot`: Tools available in Copilot CLI

Example:

```yaml
---
description: Code review specialist
tools_vscode:
  - vscode
  - read
  - search
  - serena/*
  - github/*
tools_copilot:
  - shell
  - read
  - edit
  - search
  - agent
  - serena/*
  - github/*
---
```

### Step 4: Generate and Verify

```bash
# Generate all agents
uv run python build/generate_agents.py

# Verify outputs
uv run python build/generate_agents.py --validate
```

### Step 5: Update Documentation

Add the new agent to:

- `README.md` (Agents table)
- `docs/agent-catalog.md`: run `uv run python build/generate_agent_catalog.py` (generated from `templates/agents/*.shared.md`; do not hand-edit)
- `USING-AGENTS.md` (if it exists)

## Writing a New Hook

ADR-047 (`.project-toolkit/architecture/ADR-047-plugin-mode-hook-behavior.md`) is the canonical specification for hook bootstrap. Read it before adding a new hook.

The shipped pattern:

1. **Copy the inline bootstrap from an existing hook verbatim.** Do not introduce a new resolver, do not extract to a helper, do not rewrite the manifest walk-up. The grep-style test in `tests/test_plugin_path_resolution.py` requires the literal string `os.environ.get("CLAUDE_PLUGIN_ROOT")` and a literal `os.path.isdir(_lib_dir)` validation in every file with a `from hook_utilities` or `from github_core` import. Helper-extraction breaks the test, even when it is functionally equivalent.

2. **`setup_hook_lib_path()` exists in `.claude/lib/bootstrap.py` for cases that do not need ADR-047 grep-test compliance** (for example, scripts that live outside `.claude/hooks/`). Hooks themselves must use the inline form.

3. **Pick the right exit code on bootstrap failure.** Use `sys.exit(2)` for blocking hooks (the missing lib means the hook cannot run, so the gate must fail closed). Use `sys.exit(0)` for non-blocking hooks where a missing lib should not stop the user. Add the inline annotation `# Non-blocking hook: exit 0 on bootstrap failure (intentional, not a typo)` next to a `sys.exit(0)` so the next reader does not "fix" it.

4. **Canonical implementation examples.** Pick a sibling at the same blocking/non-blocking tier:
   - Blocking (exit 2): none. ADR-097 retired every tool-call hook, so no
     blocking example ships. A new one must clear
     `.claude/skills/skillforge/references/rule-tool-use-hook-bar.md` before it is written, not after.
   - Non-blocking (exit 0): `.claude/hooks/SessionStart/invoke_context_loader.py`,
     `.claude/hooks/SessionEnd/invoke_memory_reflection.py`

   Internal policy and advisory hooks were removed under ADR-084 in issues #3184
   and #3295, and every remaining `PreToolUse`, `PostToolUse`, and
   `PostToolUseFailure` hook was retired under ADR-097. Retrieve behavioral
   guidance through static rules and skills. Push-time policy belongs in
   Lefthook and CI.

5. **Run the platform regen after adding the hook.** `uv run python build/scripts/build_all.py --platform copilot-cli` (and any other downstream platform) so the regenerated copy under `src/<provider>/hooks/` stays in sync.

6. **Before pushing, run the relevant tests.** `uv run pytest tests/test_plugin_path_resolution.py tests/test_bootstrap.py tests/hooks/ -q` is the minimum.

## Validating Prompt, Skill, and Agent Changes (ADR-057)

Changes to prompts, skills, and agent definitions can alter LLM behavior. ADR-057 requires behavioral evaluation before merging changes to these files.

### What Requires Behavioral Evaluation

| Category | File Patterns |
|----------|---------------|
| Quality gate prompts | `.github/prompts/*.md` |
| Security prompts | `.project-toolkit/security/prompts/*.md` |
| Agent definitions (Claude Code) | `.claude/agents/*.md` |
| Agent definitions (published) | `src/claude/*.md`, `src/copilot-cli/*.md`, `src/vs-code-agents/*.md` |
| Skill definitions | `.claude/skills/*/SKILL.md` |

### When to Run Evals

- **Structural changes only** (sections added, renamed, moved): Run structural tests (ADR-023). No behavioral eval needed.
- **Behavioral changes** (instructions, thresholds, decision logic): Run behavioral evals (ADR-057). Required before merge.
- **Both structural and behavioral**: Run both.
- **Ambiguous**: When in doubt, run behavioral evals.

### How to Run

Eval runs for this repository are subscription runs: no API key and no spend approval (see [Eval runs are subscription runs](evals/README.md#eval-runs-are-subscription-runs)). A `<harness>-subscription` cell needs that harness CLI on PATH and logged in. Set `EVAL_PROVIDER` first. With it unset, a run uses the metered `claude-api` cell and stops without `ANTHROPIC_API_KEY`. `--dry-run` needs no credential. See the [billing matrix](scripts/eval/README.md#providers-the-harness-x-billing-matrix).

```bash
# Live commands below use this unless they pass --provider. It runs on the claude CLI login:
export EVAL_PROVIDER=claude-subscription

# Auto-detect changes and route to correct evaluator:
uv run --frozen python scripts/eval/eval-suite.py --dry-run   # Preview what would run
uv run --frozen python scripts/eval/eval-suite.py              # Full run

# Evaluate a specific prompt change (before/after comparison):
uv run python scripts/eval/eval-prompt-change.py \
  --prompt .claude/skills/research/SKILL.md \
  --scenarios tests/evals/research-scenarios.json \
  --base-ref main

# A script with a --provider flag can name the cell there instead:
uv run python scripts/eval/eval-prompt-change.py \
  --prompt templates/agents/analyst.shared.md \
  --scenarios evals/_archive/agent-scenarios-v1/analyst-scenarios.json \
  --base-ref main --provider claude-subscription

# Replies truncated (token_limit, unscored runs)? Raise the reply budget (default 1024, max 16384):
uv run python scripts/eval/eval-prompt-change.py \
  --prompt .claude/skills/research/SKILL.md \
  --scenarios tests/evals/research-scenarios.json \
  --base-ref main --max-tokens 4096

# Security-critical prompts (5 runs, 100% pass required):
uv run python scripts/eval/eval-prompt-change.py \
  --prompt .project-toolkit/security/prompts/security-review.md \
  --scenarios tests/evals/security-review-scenarios.json \
  --base-ref main --security-critical
```

### Writing Scenario Files

Scenarios define expected LLM behavior. See `scripts/eval/examples/example-scenarios.json` for a template.

```json
{
  "scenarios": [
    {
      "id": "S1",
      "desc": "What this scenario tests",
      "input": "Simulated context the LLM receives",
      "expected_verdict": "STOP",
      "expected_reason_contains": "budget"
    }
  ]
}
```

**Minimum requirements (ADR-057):**

- At least one scenario per decision branch the change introduces or modifies
- At least one regression scenario for existing behavior the change could affect
- Store scenarios in `tests/evals/` (general) or `.project-toolkit/security/benchmarks/` (security)

### Acceptance Gate

A prompt change passes when all three criteria hold:

1. `after_score >= before_score` (no regression)
2. Targeted scenarios move from fail to pass
3. No scenario flips pass to fail without justification in the PR

### Enforcement

- **CI gate**: No CI job runs the `/spec` eval. The slash-command-quality workflow was deleted on 2026-11-25 with the other `agent-*` environment jobs, so run `eval-prompt-change.py` by hand (see ADR-057, Amendment 2026-11-25: the /spec CI leg is deleted).
- **PR review**: For prompt files without a blocking CI leg, the gate is advisory and PR review carries judgment.

### References

- [ADR-057](.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md): Full methodology
- [ADR-023](.project-toolkit/architecture/ADR-023-quality-gate-prompt-testing.md): Structural validation (complement)
- [scripts/eval/README.md](scripts/eval/README.md): Script reference and quick start

## Platform Configuration

Platform configurations in `templates/platforms/` control how agents are transformed for each platform.

### VS Code Configuration (`vscode.yaml`)

```yaml
platform: vscode
outputDir: src/vs-code-agents
fileExtension: .agent.md

frontmatter:
  model: "Claude Opus 4.6 (copilot)"
  includeNameField: false

handoffSyntax: "#runSubagent"
```

### Copilot CLI Configuration (`copilot-cli.yaml`)

```yaml
platform: copilot-cli
outputDir: src/copilot-cli
fileExtension: .agent.md

frontmatter:
  # Copilot CLI model: use CLI model identifiers (not VS Code display names)
  model: "claude-opus-5.5"
  includeNameField: true

handoffSyntax: "/agent"
```

### Key Differences Between Platforms

| Feature | VS Code | Copilot CLI |
|---------|---------|-------------|
| Model field | `Claude Opus 4.6 (copilot)` | `claude-opus-5.5` |
| Name field | Not included | Required |
| Handoff syntax | `#runSubagent` | `/agent` |
| Tools prefix | `tools_vscode` | `tools_copilot` |
| `argument-hint` | Included | Included |

> **Note:** These model values reflect the current platform configuration, not durable policy. ADR-080 governs model-pin evidence. Runtime model selection follows the current Copilot CLI contract and action inputs.

## Important: Do Not Edit Generated Files

**Never edit files directly in:**

- `src/vs-code-agents/`
- `src/copilot-cli/`

These files are auto-generated and include a header comment:

```markdown
<!-- AUTO-GENERATED FILE - DO NOT EDIT DIRECTLY
     Generated from: templates/agents/[name].shared.md
     To modify this file, edit the source and run: uv run python build/generate_agents.py
-->
```

**CI will reject PRs** that modify generated files without corresponding template changes.

## Useful Commands

```bash
# Generate all agent files from templates
uv run python build/generate_agents.py

# Verify generated files match templates (used in CI)
uv run python build/generate_agents.py --validate

# Preview what would be generated without writing files
uv run python build/generate_agents.py --what-if

# Generate with verbose logging
uv run python build/generate_agents.py
```

## CI Drift Detection

The `agent-drift-detection.yml` workflow runs on every PR that touches agent-related files. It:

1. Regenerates all platform-specific files from source templates
2. Compares generated output against committed files
3. Fails CI with an actionable diff if semantic drift is detected

### What counts as drift?

Drift is detected when any generated file (`src/vs-code-agents/*.agent.md`, `src/copilot-cli/agents/*.agent.md`) differs from what `generate_agents.py` would produce from the current templates. This includes both:

- **Content drift**, body text changed directly in a generated file
- **Frontmatter drift**, YAML frontmatter edited outside the generation pipeline

Whitespace-only differences (line endings, trailing spaces) are ignored during comparison.

### When CI fails: how to fix

```bash
# 1. Edit the source template (NOT the generated file)
code templates/agents/<agent-name>.shared.md

# 2. Regenerate
uv run python build/generate_agents.py

# 3. Commit the regenerated files
git add src/vs-code-agents/ src/copilot-cli/
git commit -m "fix(agents): regenerate from updated template"
```

### Intentional divergence (bypass procedure)

In rare cases a generated file must differ from its template. There is no commit-message bypass. Record the divergence in a committed file:

1. Add an entry to `.agents/governance/drift-allowlist.json` with the exact repo-relative `path` and a `reason`
2. Update `templates/README.md` to record the intentional difference
3. Obtain explicit code-owner approval on the PR

> **Note:** `build/generate_agents.py --validate` rejects an entry missing a path or a reason, and lists every allowed divergence in its output. The entry appears in the PR diff.

## Pre-Commit Hooks

Enable automated validation on commits:

```bash
uv run --frozen lefthook install --reset-hooks-path
uv run --frozen lefthook check-install
```

Lefthook installs shims under Git's hook directory. Linked worktrees share
those shims, and the config checksum, through the common Git directory.
Lefthook reads `lefthook.yml` at runtime, so editing the jobs under a hook type
you already have installed needs no reinstall. Adding or removing a hook type
does. `lefthook.yml` sets `no_auto_install: true` so that running Lefthook from
one worktree cannot re-sync the shims every other worktree reads, and the same
setting means a newly configured hook type has no shim until you install again.
Rerun `uv run --frozen lefthook install --reset-hooks-path` after any hook-type
change.

`pre_pr.py` runs two local gates here, and neither one is
`lefthook check-install`. That command compares the single checksum the last
installing worktree wrote, so it reports a failure in a sibling worktree whose
hooks are fine.

- `Lefthook Installed` runs `uv run --frozen lefthook version` from the active
  checkout. It proves the pinned runtime starts.
- `Git Hook Health (core.hooksPath)` reads the installed `pre-push` and
  requires Lefthook's complete generated dispatch command as the file's final
  command. It proves Git will run a hook that dispatches Lefthook, which an
  executable but inert hook would not.

Neither gate executes the shim. Unless `LEFTHOOK_BIN` is set, the shim does
resolve the binary the first gate starts, on every platform: Lefthook renders
one template, which calls the configured `lefthook_runner.py`, and the runner
tries `uv run --frozen lefthook`, then `lefthook` on `PATH` or in
`node_modules/.bin`, then exits 3 with a diagnosis. `tests/test_lefthook_integration.py`
pins the shim's order (`LEFTHOOK_BIN`, the runner, its own unreachable `PATH`
fallback, named `lefthook.exe` on Windows) on Linux, macOS, and Windows CI, and
runs the installed shim on POSIX to record which binary the runner picks
(issue #5491).

CI skips both local-clone checks because workflows invoke validation directly.
Run `uv run --frozen lefthook check-install` by hand when you want the checksum
compared; it stays the right tool for confirming your own install.

Lefthook filters staged files and runs the named pre-commit validators declared
in `lefthook.yml`. That file is the authoritative list of local Git hook jobs.

## Pre-Push Hooks

The pre-push hook validates files in the push range. Lefthook filters the
changed files and runs the named validators declared in `lefthook.yml`. Consult
that file for the current jobs instead of relying on a duplicated checklist.

Both hooks are fast feedback, and CI is the gate (ADR-135). No hook runs the test
suite, a build, a security scan, or `pre_pr.py`. CI runs them, and it also replays the
pre-commit hook on each pull request.

## Lifecycle Hooks (Claude Code)

Claude Code runs a small internal lifecycle surface from `.claude/settings.json`.
Customer-value markdown hooks remain on the plugin surface. Deterministic commit
and push checks run through Lefthook, and CI enforces them (ADR-084, ADR-135).

| Hook | File | Purpose | Bypass env var |
|------|------|---------|----------------|
| SessionStart | `invoke_context_loader.py` | Prints a static guide to finding past retrospectives and reminds about unfilled skeletons; injects no retrospective content | none (fail-open) |
| SessionStart | `invoke_checkout_freshness_check.py` | Reports how far HEAD is behind origin/main | none (fail-open) |
| UserPromptSubmit | `invoke_memory_recall.py` | Recalls relevant memories for the prompt | none (fail-open) |
| SessionEnd | `invoke_memory_reflection.py` | Persists memory confidence scores | none (fail-open) |
| PreCompact | `invoke_compact_checkpoint.py` | Snapshots WIP state before context compaction | none (always runs) |

No `PreToolUse`, `PostToolUse`, `PermissionRequest`, or `PostToolUseFailure`
hook is registered. ADR-097 retired all five, including
`invoke_observation_sync.py`, which previously synced Serena observations to
a second memory backend on this event. Every surviving hook fires once per session or per
turn, never once per tool call.

**Diagnosability:** Hook errors print to stderr. Claude Code writes the stderr of
a hook that exits 0 to its debug log only (ADR-035). The errors are tagged `[hook-error] {hook_name} {context}: {ExceptionClass}: {message}`. The
remaining hooks surface recoverable failures instead of swallowing them.

Refer to `.project-toolkit/architecture/ADR-008-protocol-automation-lifecycle-hooks.md` for the design rationale.

### Adding a New Lifecycle Hook

A new hook must satisfy the ADR-084 customer-value bar and match the existing
hook contract.

**1. Pick the event.** Common Claude Code events: `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PreCompact`, `Stop`, `SessionEnd`. The [hooks reference](https://code.claude.com/docs/en/hooks) lists all of them. One file per hook, one event per file.

**2. Create the file.** Path: `.claude/hooks/<EventName>/invoke_<purpose>.py`. Example: `.claude/hooks/PreToolUse/invoke_my_gate.py`.

**3. Use the boilerplate.** This skeleton is for an advisory hook, which fails open. For a hook that denies an action, also apply [Blocking gates](#blocking-gates) below:

```python
#!/usr/bin/env python3
"""<EventName> hook: <one-line purpose>.

Hook Type: <EventName> (blocking | non-blocking)
Exit Codes: 0 = allow, 2 = block (only if blocking)
Bypass: SKIP_<NAME>=true (or "none" if always-runs)

Related:
- Issue #<n>
- ADR-008 (lifecycle hooks)
"""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

_plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
_lib_dir = (
    str(Path(_plugin_root).resolve() / "lib")
    if _plugin_root
    else str(Path(__file__).resolve().parents[2] / "lib")
)
if os.path.isdir(_lib_dir) and _lib_dir not in sys.path:
    sys.path.insert(0, _lib_dir)

try:
    from hook_utilities import get_project_directory as _get_project_directory

    def get_project_directory() -> Path | None:
        result = _get_project_directory()
        return Path(result) if result else None
except ImportError:

    def get_project_directory() -> Path | None:
        env_dir = os.environ.get("CLAUDE_PROJECT_DIR")
        if env_dir:
            return Path(env_dir)
        current = Path.cwd()
        while current != current.parent:
            if (current / ".git").exists():
                return current
            current = current.parent
        return None


def main() -> int:
    if sys.stdin.isatty():
        return 0
    try:
        stdin_data = sys.stdin.read()
        if not stdin_data.strip():
            return 0
        hook_input = json.loads(stdin_data)
    except Exception as e:
        print(f"[hook-error] invoke_<purpose> stdin: {type(e).__name__}: {e}", file=sys.stderr)
        return 0  # fail-open: class-3 advisory, ADR-066 D4

    # Correlation IDs for audit
    session_id = str(hook_input.get("session_id", ""))
    tool_use_id = str(hook_input.get("tool_use_id", ""))

    # ... your logic here ...

    return 0


if __name__ == "__main__":
    sys.exit(main())
```

**4. Audit every terminal.** If your hook makes a decision (allow/block/bypass), log it. Include `decision`, `reason`, `session_id`, `tool_use_id`, `schema: 1`. Wrap append-mode opens with `hook_utilities.lock_file`/`unlock_file` to survive parallel sessions (cross-platform, Windows + POSIX). Silent fail-open is a bug.

**5. UTC dates only.** Use `datetime.now(tz=UTC).strftime("%Y-%m-%d")` for any date-derived path or timestamp. Naive `datetime.now()` will mismatch hooks running at UTC and split audit/session files across days.

**6. Stderr on broad except.** Every `except Exception:` block must `print(f"[hook-error] <hook> <ctx>: {type(e).__name__}: {e}", file=sys.stderr)` before returning. An advisory hook then returns 0. A blocking gate prints the type without `{e}` and returns 2 (see [Blocking gates](#blocking-gates)).

**7. Register in `.claude/settings.json`.** Add an entry under the matching event with `timeout: 5` (seconds). A hung hook without a timeout blocks the session, defeating fail-open. A blocking gate also sets `"onFailure": "block"`.

```json
{
  "type": "command",
  "command": "cd \"$CLAUDE_PROJECT_DIR\" && python3 -u .claude/hooks/<EventName>/invoke_<purpose>.py",
  "timeout": 5,
  "statusMessage": "<one-line description>"
}
```

**8. Document the bypass env var.** Add a row to the Lifecycle Hooks table in this file. If your hook always runs (no bypass), say "none" explicitly.

**9. Write tests.** Path: `tests/test_<purpose>.py`. Cover at minimum the happy path, empty stdin, and an internal error. An advisory hook returns 0 on both failures, and it returns 0 silently on TTY stdin. A blocking gate returns 2 on both failures. Use `datetime.now(tz=UTC)` in test fixtures so they don't TZ-flake.

**10. Update ADR-008's Implementation Status table** with a row for the new hook, and bump the count of hooks in CONTRIBUTING.md and the PR description.

#### Blocking gates

A gate denies a specific dangerous action, so it fails closed. A hook qualifies only when it
meets the bar in [ADR-035](.project-toolkit/architecture/ADR-035-exit-code-standardization.md):
the event can block, and the harm is concrete and hard to reverse. Everything else stays advisory.

Replace the skeleton's `main()` with this one. `find_violation` holds your logic and returns the
reason to deny, or `None`:

```python
def main() -> int:
    if os.environ.get("SKIP_<GATE>_GATE") == "true":
        note = "[hook-bypass] invoke_<purpose>: SKIP_<GATE>_GATE=true"
        print(note, file=sys.stderr)
        print(json.dumps({"systemMessage": note}))
        return 0
    try:
        hook_input = json.loads(sys.stdin.read())
        reason = find_violation(hook_input)
    except Exception as e:
        print(
            f"[hook-error] invoke_<purpose>: cannot check <invariant>: {type(e).__name__}. "
            "To recover, ask the user to set SKIP_<GATE>_GATE=true.",
            file=sys.stderr,
        )
        return 2  # fail closed: class-1 gate, ADR-066 D4
    if reason:
        print(f"Blocked: {reason}", file=sys.stderr)
        return 2
    return 0
```

- **Deny with exit 2.** Print the reason to stderr. By default, exit 1 with no JSON
  does not block on Claude Code: the action proceeds.
- **Return 2 on the gate's own error too.** Empty or malformed stdin is an error, so this version
  has no early `return 0` for it. All of the gate's logic runs inside the `try`.
- **Set `"onFailure": "block"` in the registration** (Claude Code v2.1.295 or later). Without it, a
  timeout or an exit 1 crash lets the action through. The field has no effect on `Stop`,
  `SubagentStop`, `TaskCompleted`, or `TeammateIdle`.
- **On `Stop`, `SubagentStop`, `TaskCompleted`, `TeammateIdle`, and a plugin's `UserPromptSubmit`,
  keep `No such file` and `can't open` out of stderr.** There, Claude Code reads exit 2 with blank
  stdout and either phrase as a missing script, and it does not block. So the `except` above prints
  the exception type without its message. Do not echo input text, and capture the stderr of a child
  process. Put the full message in the audit record. A gate that cannot keep stderr clean prints
  `json.dumps({"decision": "block", "reason": reason})` as its only stdout and returns 0, to deny
  and on its own error, here and in steps 6 and 9. Capture the stdout of each child process too. In
  a dispatch group, use that form on `Stop` and `SubagentStop` only (ADR-035). A gate that Copilot
  CLI also runs must use it on those two events, because exit 2 only warns there. On
  `UserPromptSubmit`, neither form blocks on Copilot CLI.
- **Show each bypass.** Stderr at exit 0 goes only to the debug log. The `systemMessage` shows the
  user a warning, but some events discard it and a dispatch group can hide it. So write the
  step 4 audit record for a bypass too. The bypass returns before the stdin read, so leave
  `session_id` and `tool_use_id` empty there.
  An audit write that fails must not change the decision: catch it and print its type,
  without the message, to stderr.
- **Give two ways out.** The `SKIP_<GATE>_GATE` variable is the first. A gate that cannot start does
  not read it, so the file header also names
  `claude --settings '{"disableAllHooks": true}'` (ADR-066 D8).
- **Test the failure paths.** Empty stdin, bad stdin, and an internal error each return 2 with the hook name on
  stderr, or return 0 with block JSON that names the hook. A failed audit write leaves the decision as
  it was. On the events that read a phrase as a missing script, also check that stderr has neither
  phrase, or that stdout is only the block JSON.

## Session Protocol

This project preserves continuity through per-issue handoffs and Serena memory.
Committed session logs are optional.

### Session Logs

Create a log at `.project-toolkit/sessions/YYYY-MM-DD-session-NN.json` only when you
want an explicit committed record. Any staged or explicitly supplied log must
pass `scripts/validate_session_json.py`.

### QA Validation

The pre-commit hook validates that QA has been performed for sessions involving code changes. There are two exemptions:

| Exemption Type | When to Use | Evidence Value |
|----------------|-------------|----------------|
| **Docs-only** | All changes are documentation files (Markdown) with no code, config, or test changes | `SKIPPED: docs-only` |
| **Investigation-only** | Session is research/analysis with only investigation artifacts staged | `SKIPPED: investigation-only` |

**Investigation artifacts** (allowlist for investigation-only exemption):

- `.project-toolkit/sessions/` - Optional session logs and per-issue handoffs
- `.project-toolkit/analysis/` - Research findings
- `.project-toolkit/retrospective/` - Learning extractions
- `.serena/memories/` - AI memory updates
- `.project-toolkit/security/` - Security assessments

See [ADR-034](.project-toolkit/architecture/ADR-034-investigation-session-qa-exemption.md) for the full specification.

## Running Tests

### Automated Quality Gates (Shift Left)

The repository enforces quality automatically at multiple stages:

| Stage | What Runs | Trigger |
|-------|-----------|---------|
| **Pre-commit hook** | Python linting (ruff), Markdown linting | Every commit |
| **Pre-push hook** | Ref guards, and type checks on the changed files | Every push |
| **CI pytest.yml** | Full pytest suite, zero-collection guard, pip-audit, ruff security rules | Every PR/push to `main`/merge queue |

Run targeted `uv run --frozen pytest <paths>` locally when changing code or tests; CI (`Run Python Tests`) runs the full suite before merge.

### Type and Complexity Baselines

mypy runs in strict mode. ruff enforces C901 with a max complexity of 15.
Code that failed either check when it landed sits in a baseline in `pyproject.toml`:

- The "Strict-mode baseline" `[[tool.mypy.overrides]]` entries. Each turns off only the strict checks its listed modules failed, which is one to three checks, so the rest of strict still applies. The baseline covers the code the mypy gate checks. The gate skips `src/claude/skills/`, because `.claude/skills/*` are symlinks into it, so that tree is not type-checked yet.
- The `[tool.ruff.lint.extend-per-file-ignores]` table. Each entry waives C901 for one file.

The baselines may only shrink. Do not add an entry for new code; fix the code.
When you fix a listed module or file, delete its entry in the same change.
`tests/test_strict_baselines.py` fails on a stale C901 entry and
`tests/test_mypy_strict_baseline.py` on a stale mypy entry. Both read their
baseline size from a constant in `tests/strict_baseline_helpers.py`, so adding an entry fails until you raise the
matching constant in the same diff, which is the edit a reviewer sees.

### Unused-Argument Baseline

`scripts/validation/check_unused_arguments.py` runs `ruff check --select ARG --isolated` over the tracked
Python files under `scripts`, `src/claude`, `templates/hooks`, `.claude/lib`, and `.claude/skills`. It
reports unused function, method, and lambda arguments (`ARG001` to `ARG005`). ruff resolves names per
function, so an unused `path` or `args` is reported even when another function reads that name. The gate
ignores `# noqa` comments, so a `# noqa` on a `def` line does not hide a finding. `--isolated` makes ruff
read no config file, so `per-file-ignores`, `exclude`, `extend-exclude`, `dummy-variable-rgx`, and a nested
`ruff.toml` cannot hide one either.

The gate does not catch unused imports, functions, classes, variables, or unreachable code. Other
checks cover some of those: the repo-wide ruff `F` rules for imports, and `check_unreachable_code.py`
for statements after a terminator. ARG is not in the repo-wide ruff `select`, because that would turn
every baseline entry red in the other ruff gates. ruff also exempts these shapes, so the gate never sees
them: a stub body (`pass`, `...`, a docstring alone, or `raise NotImplementedError`), a method decorated
`@override`, `@abstractmethod`, or `@overload`, a dunder method such as `__eq__`, a function that calls
`locals()`, and any argument with a leading underscore.

Files under a `tests` directory are skipped, and so are generated copies named in `EXCLUDED_PATHS`:
each copy is scanned once, at the file it is rendered from. Untracked drafts are not scanned. A tracked file is read from the working tree, so an uncommitted edit to
a tracked file can fail a local run that CI passes.
It runs in the `pytest` workflow, and on demand as the `Unused Argument Detection` gate in
`pre_pr.py`.

Findings that existed when the gate landed sit in `scripts/validation/unused_arguments_baseline.txt`.
Each line is `<path>: <rule code> <argument> in <owner>`, where the owner is the function that holds the
argument (`Class.method` for a method), with no line number. A failure prints the line ruff reported for
each new finding.

The baseline may only shrink, and the gate enforces it. It reads the baseline as committed at the merge
base (`git merge-base HEAD <base-ref>`) and fails on any line your branch added, so swapping one line for
another fails too. This follows the merge-base idea of the ratchets in `scripts/ci`, with a committed
baseline file instead of a count, because a count lets a swap pass. Because the file is shared, two
branches that edit adjacent lines can conflict. Two branches that each fix a different finding delete
different lines, and git merges that cleanly only when the deleted lines are not adjacent. When they are
adjacent, git reports a conflict; resolve it by keeping both deletions.
Do not add a line for new code; use or remove the argument, or prefix it with an underscore when a
signature must keep it. When you fix a listed finding, delete its line in the same change.

When git reports a file as renamed, change the path on that file's baseline lines and nothing else. The
merge-base comparison follows the rename, so no line counts as added. A path rewrite for a file git does
not report as renamed counts as growth. Renaming a function, or moving it to another class, changes the
owner in its key, so a listed finding there reads as new: use or remove the argument in that change.
`--base-ref` names the ref; with none, the gate tries `refs/remotes/origin/HEAD`, `origin/main`, then
`main`, and exits 2 when none resolves. CI passes the fetched base branch. The first run is decided by
whether the merge base carries `check_unused_arguments.py`; once it does, a baseline missing from its path
fails the gate (exit 1).

Not handled: two branches that each remove one of two reads of an argument can merge into a tree with a
new finding that neither branch saw. The gate fails on the base branch then, and the fix is to use or
remove the argument.

A ruff upgrade that reports new ARG findings has no baseline path: the upgrade change must use, remove,
or underscore-prefix those arguments. `uv.lock` pins ruff, so the gate changes only when a pull request
changes the lock. A message-format change that drops the backquoted argument name makes the gate exit 2,
not pass. The author of the upgrade change owns a red gate.

### Import Boundaries

`lint-imports` ([import-linter](https://import-linter.readthedocs.io/)) checks the contracts in `pyproject.toml` under `[tool.importlinter]`.
The pytest workflow runs `uv run --frozen --extra dev lint-imports --no-cache`. Run the same command on demand.
Each contract enforces a rule the repository already states:

- The packages `build/scripts/lib_mirror.py` ships into plugin lib trees (`scripts/hook_utilities`, `scripts/github_core`, `scripts/ai_review_common`, `scripts/failure_classifier`, `scripts/receipts`) do not import each other. The mirror rewrites `from scripts.<pkg> import` to `from . import`, so a sibling import would break in the shipped copy.
- Those packages import nothing else from `scripts/`, `memory_enhancement/`, or `tests/`. The mirror copies these packages and one sidecar file (`scripts/validation/validate_review_marker.py`, which no contract covers), so those trees never ship (`.claude/rules/plugin-self-containment.md` MUST 1).
- Those packages do not import a `[project]` dependency, because shipped scripts run under bare `python3` (MUST 4 of the same rule). The contract names the six `[project]` packages; a grimp scan in `tests/test_import_linter_contracts.py` fails on any other non-stdlib import.
- `scripts` and `memory_enhancement` never import `tests`, which is not part of the installed package.

The gate shares the topic with two older validators and does not repeat them.
`check_plugin_root_interpreter.py` also runs two scans that start from files, not invocations. Rule 4 flags a single-root `CLAUDE_PLUGIN_ROOT` in any tracked file under `templates/`, `src/`, `.claude/`, `scripts/`, `build/`, or `packages/`. Rule 5 flags an unguarded third-party import at module level in `src/claude/skills/` and `src/claude/lib/`; a `try`/`except ImportError` import whose handler neither re-raises nor exits counts as guarded. Allowed Claude-only files live in `plugin_root_interpreter_allowances.py`.
`scripts/validation/check_plugin_root_interpreter.py` and `check_doc_interpreter_portability.py` start from an invocation: a documented or plugin-root `python3 <script>` command. They walk that script's module-level imports for anything outside the standard library.
A lib module that no invoked script reaches at import time goes unchecked by both invocation scans; rule 5 still checks it when it lives under `src/claude/lib/` or `src/claude/skills/`. Both treat an import of another tracked repository module as allowed, so neither catches a sibling or `scripts/` import.
`lint-imports` starts from the shipped packages: it checks every module in them, including imports inside functions, which the module-level walk of those validators skips. It also flags imports inside `try` blocks, which those validators walk but this gate cannot excuse as guarded.
A guarded import that complies with MUST 4, such as `bot_config -> yaml`, still needs an `ignore_imports` entry.

Three limits apply. `grimp` (the graph library under import-linter) reads only directories that hold an `__init__.py`, so a `tests` import under `scripts/ci` or `scripts/eval` escapes the contracts.
`tests/test_import_linter_source_scans.py` scans every `scripts/` and `memory_enhancement/` file for that import and checks the shipped packages have no directory without `__init__.py`.
`grimp` also collapses an import of an `__init__`-less directory, such as `scripts.ci.tool`, to the bare `scripts` package, so `shipped-lib-self-contained` stays KEPT for it. The `grimp` scan in `tests/test_import_linter_contracts.py` catches that case in pytest, not in the pre-push or pre-PR run.
An ignored import also hides the modules that import the ignored module. `tests/test_import_linter_source_scans.py` pins the modules that fail without PyYAML, a set that is now empty.

The `ignore_imports` entries are existing debt, one comment each. They shrink as debt is paid. The one reason to add an entry is a compliant guarded import, as above.
Delete an entry in the change that removes its import, and lower `IGNORE_IMPORTS_BASELINE` in `tests/test_import_linter_contracts.py` in the same diff. `lint-imports` fails on an entry that no longer matches.
The test pins the entry count in that constant, so a new entry fails until you raise it in the same diff. It checks the count only: swapping one entry for another passes it, so a reviewer must read that change.

### Manual Testing (Optional)

For local debugging or development iteration:

```bash
# Python tests
uv run pytest                               # All tests
uv run pytest tests/test_example.py         # Specific file
uv run pytest --cov --cov-report=html       # With coverage

# Security scanning (also runs in CI)
uv run pip-audit                            # Dependency vulnerabilities
uv run ruff check .                         # Lint, including the security rules that replaced bandit
```

### Agent Generation Tests

```bash
# Run generation tests
uv run pytest tests/build_scripts/test_generate_agents.py
```

### Reading the Flaky Test Report

When a CI pytest leg fails, `pytest.yml` reruns only the failed tests once.
The rerun is serial and capped at 25 tests. `scripts/ci/flaky_test_report.py` then classifies each failure.

- **flaky**: the test failed, then passed on rerun.
- **consistent**: the test failed both times. Treat it as a real failure.
- **unclassified**: no verdict. The rerun was skipped above the cap, did not finish, or gave an unusable result.

The table appears in the leg's job summary, under "Flaky test report".
Each flaky test also raises a warning annotation.
The `flaky-tests-<partition>` artifact holds the same result as JSON.

Detection never masks a failure. The leg stays red even when every failure was flaky.
Fix the flaky test, then push again or re-run the job.

## Copilot CLI Version Management

The CLI smoke (`.github/workflows/plugin-cli-smoke.yml`) no longer runs a Copilot leg: it was deleted on 2026-11-25 with the other `agent-*` environment jobs, and the `ai-review` action reviews with Claude and does not install Copilot (REQ-047, issue #6069). The Copilot CLI pin stays maintained for local use and for a restored leg, and the version is pinned to prevent regressions from auto-updates.

### Current Pin

The only pin is `@github/copilot` in `.github/cli-smoke/copilot/package.json`. Its `package-lock.json` holds the integrity hashes. No workflow step installs it now, and `check_copilot_version_pin.py` still guards the pair. Renovate maintains it.

`scripts/validation/check_copilot_version_pin.py` rejects known-bad pins in that manifest. It is a denylist guard, not the version source or proof of runtime compatibility. See [ADR-094](.project-toolkit/architecture/ADR-094-govern-copilot-cli-compatibility.md) for the known-bad guard policy. That ADR's Amendment still names the former workflow env pin; use this section for the pin location until the ADR is amended.

### CLI Smoke Gate

`.github/workflows/plugin-cli-smoke.yml` runs on pull requests. It proves the plugin loads in Codex on Ubuntu, macOS, and Windows, that the repo root loads as a Pi package on Ubuntu, and that the Claude CLI discovers the plugin hooks on Ubuntu. A path filter (`scripts/validation/cli_smoke_paths.py`) runs the legs only when a change touches a plugin-shipped path. Lefthook's `hook-anchoring-e2e` and `plugin-load-e2e` pre-push gates mirror that list, and `tests/validation/test_cli_smoke_paths.py` fails when they drift. A local push runs the smoke with the harness you use locally, `claude` or `codex`, on your own login. It never calls Copilot, and CI has no Copilot or prompt-based Claude leg. Deleting those legs on 2026-11-25 also dropped their credential-free checks: the zero-token Claude and Copilot plugin-load tests on three operating systems, and the Windows Copilot install isolation test (`TestCopilotBinaryInstall`, issue #3324).

The `CLI Smoke Result` check is advisory (owner decision 2026-11-05, ADR-114). It is not in the branch ruleset, and the readiness check does not block on it. It passes when no smoke path changed, and otherwise needs every leg green. Every leg needs no credential and no approval. A fork PR that touches a smoke path fails the result, because the trusted-context gate rejects forks. A maintainer reruns it from a same-repo branch.

### Why Version Pinning

Copilot CLI's npm package contains a loader that delegates to a platform-specific binary. This binary auto-updates independently of the npm package version. npm version pinning alone is insufficient; the `--no-auto-update` flag prevents the binary from self-updating during CI runs.

### Validating Agent Frontmatter

After modifying agent templates or platform configs, validate agents load correctly:

```bash
# Check installed version
copilot --no-auto-update --version

# Test a single agent with debug logging (check for warnings)
copilot --no-auto-update --log-level all --agent analyst --prompt "Reply with only the word OK"

# Test all shared agents
for agent in analyst architect critic devops high-level-advisor implementer independent-thinker memory orchestrator pr qa retrospective roadmap security; do
  copilot --no-auto-update --log-level all --agent "$agent" --prompt "Reply OK" 2>&1 | grep -i warning && echo "FAIL: $agent" || echo "PASS: $agent"
done
```

### Local Workflow Testing with gh act

Use `gh act` (nektos/gh-act) to simulate CI workflows locally:

```bash
# Install gh act extension (one time)
gh extension install nektos/gh-act

# Pull Docker image (one time, ~600MB)
docker pull catthehacker/ubuntu:act-latest

# Dry run (validate workflow structure)
gh act pull_request -n -W .github/workflows/ai-spec-validation.yml

# Full run (single job)
TOKEN=$(gh auth token)
gh act pull_request \
  -j "validate-spec" \
  -W .github/workflows/ai-spec-validation.yml \
  -s "GITHUB_TOKEN=$TOKEN" \
  -P ubuntu-latest=catthehacker/ubuntu:act-latest
```

**Known limitation:** PowerShell composite action steps fail with "Exec format error" in `act`. This is a known `act` limitation, not a workflow bug.

### Upgrading the Copilot CLI Pin

When changing the Copilot CLI version pin:

1. Install the new version locally: `npm install -g @github/copilot@X.Y.Z`
2. Run the agent validation loop above
3. In `.github/cli-smoke/copilot/`, set the new version in `package.json`, then run `npm install --package-lock-only --ignore-scripts`
4. Run `gh act` dry-run to validate workflow structure
5. Run `uv run pytest tests/test_check_copilot_version_pin.py`
6. Run `uv run python scripts/validation/check_copilot_version_pin.py`

Routine version bumps do not require an ADR edit. See `.serena/memories/copilot/copilot-cli-frontmatter-regression-runbook.md` for the diagnostic runbook.

## Pull Request Guidelines

1. **Spec references**: Feature PRs (`feat:`) require spec references (issue, REQ-*, or `.project-toolkit/planning/` files)
2. **Template changes**: Always include both template and generated files
3. **Validation**: Run `uv run python build/generate_agents.py --validate` before submitting
4. **Tests**: Ensure all tests pass
5. **Documentation**: Update relevant docs if adding new agents
6. **Commit messages**: Use conventional commit format (e.g., `feat(agent):`, `fix(template):`)

### PR Description Validation

The `Validate PR` workflow runs `scripts/validation/pr_description.py` to compare files mentioned in the PR description against files in the diff. Paths under a change heading (`## Changes`, `## What changed`, `## Per-file changes`, `## Files Changed`, `## Changed Files`) are change claims, whether inline code, bold, list items, or links. With no change heading, bold and list-item paths anywhere are claims. If a claimed file is not in the diff the validator emits a `CRITICAL` issue and the workflow fails.

Check a body before the PR opens with `uv run --frozen python -I scripts/validation/pr_description.py --body-file <path> --base origin/main`. It reads the local diff, makes no network call, and exits 1 on the same `CRITICAL` finding.

#### Contextual Reference Sections

To reference an existing file as context (a pattern source, a related spec, prior art) without it being treated as a change claim, place the mention under one of these h2 sections:

- `## Test Plan`
- `## Design Decisions`
- `## Related`
- `## References`
- `## See Also`
- `## Notes`
- `## Background`
- `## Inspired By`
- `## Pattern From`
- `## Prior Art`

The validator strips these sections before extracting file mentions, so any inline-code filenames inside them are ignored.

#### Bypassing Description Validation

For PRs where the contextual section allowlist does not fit (e.g. a bold or bulleted path in a body with no change heading), ask a human maintainer to apply the `description-validation-bypass` label. Do not apply it yourself.

1. A human maintainer MUST add the `description-validation-bypass` label (case-insensitive match)
2. The validator still runs and prints all issues for visibility, but exits 0
3. The bypass is visible in the PR labels and auditable
4. When run in CI, the bypass also appends a structured record to `GITHUB_STEP_SUMMARY` (marker: `<!-- DESCRIPTION-VALIDATION-BYPASS -->`) so audit tooling can count usage without parsing logs
5. Use this sparingly; prefer rewriting the description to use a contextual section

#### Bypassing the Vernacular Gate

The `Vernacular Gate` check scans the lines a PR changes in Markdown files and templates, and the PR description, for AI vernacular and banned words. It skips generated copies, `.agents/archive/`, `evals/`, and `tests/`. When it fails, `Vernacular Suggestions` scans the same commit and posts a review:

- A banned word on its own with a plain synonym gets a suggestion you can apply, unless the word looks like a flag (`--word`) or a key (`word:`). So does a dash, unless the change could break the Markdown around it.
- Any other finding, such as contrast framing, gets a comment only, because it needs a rewrite.
- A finding in the PR description is an annotation on the check, because GitHub has no line to comment on.
- One review holds at most 30 comments. The check log lists every finding.

The check ignores `comprehensive`, `nuanced`, `moreover`, and `additionally`, which `prose_lint.py` rates as low signal. It also ignores a PR description that Renovate or Dependabot wrote.

Scan the changed files before you push. This does not read the PR description:

```bash
python3 scripts/ci/vernacular_gate.py --base-ref origin/main
```

Rewrite the line, or put a literal use in backticks. When a finding is a false positive, ask a human maintainer for the `ci:skip-vernacular` label. Do not apply it yourself.

1. A human maintainer MUST add the `ci:skip-vernacular` label (case-insensitive match)
2. The check re-runs when the label is added or removed, and the job summary records how many findings the label lifted
3. The scan still prints each finding, but it exits 0 and no suggestion is posted
4. The label does not lift the PR description check, which rejects dashes on its own

### Spec Reference Best Practices

For traceability and AI-assisted validation:

- **Features (`feat:`)**: Always link to an issue or create a planning document in `.project-toolkit/planning/` before submitting
- **Bug fixes (`fix:`)**: Link to issue if it exists; for complex bugs, explain root cause
- **Refactors (`refactor:`)**: Explain rationale and scope in PR description
- **Documentation (`docs:`)**: Spec references not required
- **Infrastructure (`ci:`, `build:`, `chore:`)**: Link to related infra/CI/tooling issue or spec; call out operational risk and rollback plan if applicable

Supported reference formats:

- Issue links: `Closes #123`, `Fixes #456`, `Implements #789`
- Requirement IDs: `REQ-001`, `DESIGN-002`, `TASK-003`
- Spec files: `.project-toolkit/specs/requirements/...`, `.project-toolkit/planning/...`

The AI Spec Validation workflow will check for these references on all PRs.

## Claude Router Plugin

This project supports the [Claude Router](https://github.com/0xrdan/claude-router) plugin for intelligent model routing and cost optimization.

### What is Claude Router?

Claude Router automatically directs queries to the most cost-effective Claude model (Haiku, Sonnet, or Opus) based on task complexity, reducing costs by up to 98% without sacrificing quality.

### How It Works

**Routing Logic:**

- **Fast (Haiku):** Simple queries, factual questions, syntax help
- **Standard (Sonnet):** Bug fixes, feature implementation, code review, refactoring
- **Deep (Opus):** Architecture decisions, security audits, multi-file refactors, system design

**Classification Mechanism:**

1. **Rule-Based (Primary):** Instant pattern matching (~0ms latency, no API costs)
2. **LLM Fallback (Secondary):** Uses Haiku for edge cases (~100ms latency, ~$0.001 per classification)

### Installation

**Option 1 - Plugin Marketplace (Recommended):**

```bash
# In any Claude Code session:
/plugin marketplace add 0xrdan/claude-router
/plugin install claude-router@claude-router-marketplace
```

Then restart Claude Code to load the plugin.

**Option 2 - One-Command Install:**

```bash
curl -sSL https://raw.githubusercontent.com/0xrdan/claude-router/main/install.sh | bash
```

**Option 3 - Manual Install:**

```bash
git clone https://github.com/0xrdan/claude-router.git
cd claude-router && ./install.sh
```

**Important:** Choose only one installation method to avoid conflicts.

### Configuration

**API Key (Required for LLM Fallback):**

Set your Anthropic API key as an environment variable:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Or add to `.env` file.

**Routing Enforcement:**

This repository does not configure claude-router enforcement rules. Root `AGENTS.md` (Routing section) covers skill routing only. Add a directive rule to your own instructions if you want routing directives to spawn an executor subagent.

### Usage

**Automatic Routing (Default):**

Submit queries normally. The UserPromptSubmit hook automatically classifies and routes them.

**Manual Override:**

Force a specific model when needed:

```bash
/route fast <query>     # Use Haiku
/route standard <query> # Use Sonnet
/route deep <query>     # Use Opus
```

**View Statistics:**

```bash
/router-stats
```

Displays routing history and cost savings metrics.

### Notes

- The marketplace must be added per project (updates are automatic thereafter)
- Classification uses instant rule-matching when possible
- LLM fallback only triggers for uncertain cases
- Token overhead optimized to ~3.4k tokens per interaction
- Slash commands (`/route`, `/router-stats`) and router questions are handled directly, not routed

## Third-Party License Attribution

This project ships plugins via `.claude-plugin/marketplace.json`. Any
third-party component redistributed in a shipped plugin path requires
license attribution in `THIRD-PARTY-NOTICES.TXT`.

### What Requires Attribution

| Component Type | Example | Requires Attribution |
|----------------|---------|---------------------|
| Forked/vendored source code | SkillForge | Yes |
| Runtime dependencies in shipped `requirements.txt` | anthropic SDK | Yes |
| Dev-only tools | pytest, ruff | No |
| CI infrastructure | GitHub Actions | No |
| Transitive pip packages | pydantic, httpx | No |
| Test frameworks | pytest, pytest-cov | No |

### Adding a New Third-Party Component

1. Verify the license is compatible with Apache-2.0 (see `docs/third-party-license-attribution.md`)
2. Add the component to `FORKED_COMPONENTS` or `RUNTIME_DEPENDENCIES` in
   `scripts/generate_third_party_notices.py`
3. Run `uv run python3 scripts/generate_third_party_notices.py` to regenerate
4. Commit both the script and `THIRD-PARTY-NOTICES.TXT` together
5. Run `--check` mode to verify: `uv run python3 scripts/generate_third_party_notices.py --check`

### Full Policy

See `docs/third-party-license-attribution.md` for the complete policy,
license compatibility matrix, and compliance checklist.

## Security Scanning

The `semgrep-changed-files` job in `pytest.yml` runs
[Semgrep](https://semgrep.dev/docs/) on changed code files, and a finding blocks the
merge. No local hook runs Semgrep. See
[ADR-054](.project-toolkit/architecture/ADR-054-local-security-scanning.md) for the
decision rationale.

### Restoring the Pinned Scanner

```bash
# Restore every development and hook dependency
uv sync --frozen --extra dev

# Verify the pinned Semgrep executable
uv run --frozen --extra dev semgrep --version
```

Do not install or select a separate Semgrep version for repository hooks. The
frozen uv environment is the supported runtime. A missing scanner fails the scan as
an environment failure.

### Security Scan Process

The CI job calls
`scripts/validation/git_hook_policy.py semgrep-range --base <ref>`. Run the same command
on demand with `--base origin/main`. It:

1. Takes the commits between the base and `HEAD`
2. Resolves the exact changed files of that range
3. Materializes the scanned tree without trusting the working tree
4. Filters to supported extensions: `.py`, `.ps1`, `.psm1`, `.js`, `.ts`, `.yaml`, `.yml`
5. Runs the pinned scanner with native suppressions and ignore files disabled
6. Stops itself at 480 seconds, inside the 10-minute limit of the CI job, so the log
   names the cause

**Severity thresholds:**

| Semgrep severity | Action |
|------------------|--------|
| `ERROR`, `HIGH`, `CRITICAL` | A finding blocks the merge |
| `WARNING`, `MEDIUM`, `INFO`, `LOW`, `INVENTORY`, `EXPERIMENT` | Findings are advisory |

The gate scans without a severity filter and reads severities from the JSON
findings. Scanner failures, missing target coverage, and unrecognized scan
errors fail the job.

One rule has a narrower test. The gate clears a finding from
`sqlalchemy-execute-raw-query` when the file itself proves that the SQL is
constant: only literals, and names that the file always binds to constants. SQL
that uses a function parameter, an attribute, or any call except `.format()` and
`.join()` still blocks. So does a file that imports a function named `execute`,
and a later argument that builds text from runtime values with an f-string, `+`,
`%`, `.format()`, or `.join()`, unless the argument is a tuple, list, or dict.
Pass runtime values as bound parameters (`execute("... WHERE id = ?", (value,))`).
Write table and column names as literals or module constants. A file that uses
`vars`, `setattr`, `eval`, or another binder listed in `scripts/validation/semgrep_constant_sql.py` clears
literals only. When the scan passes, the gate prints a `NOTE` for each finding it
cleared. The gate also prints a `NOTE` for each proof that stops on an error.

### Security Scan Findings

Inline scanner suppressions are prohibited. Fix the finding or rewrite the code
so the scanner can prove the operation is safe. A false positive that cannot be
removed without a suppression requires security review and a policy change
before merge.

### Resolving Security Scan Findings

Fix blocking findings before you merge. Do not bypass the scanner.

## Questions?

If you have questions about contributing, please open an issue or discussion.
