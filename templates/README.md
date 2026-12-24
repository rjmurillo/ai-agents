# Agent Templates

This directory contains the shared agent template system for generating platform-specific agent definitions.

> **Governing procedure**: [ADR-036: Two-Source Agent Template Architecture](../.project-toolkit/architecture/ADR-036-two-source-agent-template-architecture.md): superseded in governance by [ADR-052](../.project-toolkit/architecture/ADR-052-template-strategy.md), but ADR-036's procedure below is still what runs; ADR-052 is accepted target state, not yet implemented.

## Directory Structure

```text
templates/
  agents/                    # Shared agent definitions (SOURCE OF TRUTH)
    analyst.shared.md        # Analyst agent template
    architect.shared.md      # Architect agent template
    implementer.shared.md    # Implementer agent template
    orchestrator.shared.md   # Orchestrator agent template
    ...                      # Other agent templates
  platforms/                 # Platform-specific configurations
    vscode.yaml              # VS Code / GitHub Copilot settings
    copilot-cli.yaml         # Copilot CLI settings
  toolsets.yaml              # Named tool groups for reducing duplication
  README.md                  # This file
```

## How It Works

### Template System

The template system maintains a single source of truth for agent behavior while generating platform-specific outputs:

1. **Shared Templates** (`agents/*.shared.md`): Define agent behavior, responsibilities, and content
2. **Toolset Definitions** (`toolsets.yaml`): Named groups of tools to reduce duplication
3. **Platform Configs** (`platforms/*.yaml`): Specify platform-specific settings (model, tools, syntax)
4. **Generation Script** (`build/generate_agents.py`): Transforms templates into platform-specific files

### Toolsets

Toolsets are named collections of tools that reduce duplication across agent templates.
Instead of listing the same tools in every agent, define them once and reference by name.

This concept aligns with [GitHub MCP Server toolsets](https://github.blog/changelog/2025-12-10-the-github-mcp-server-adds-support-for-tool-specific-configuration-and-more/) where related tools are grouped (e.g., `repos`, `issues`, `pull_requests`).

**Defined toolsets** (`toolsets.yaml`):

| Toolset | Tools | Used By |
|---------|-------|---------|
| `editor` | vscode, read, edit, search | architect, critic, and other agents |
| `executor` | vscode, execute, read, edit, search | orchestrator, implementer, qa, devops |
| `knowledge` | cloudmcp-manager/\*, serena/\*, memory | Most agents |
| `github-research` | 7 GitHub search/read tools | analyst |
| `github-oversight` | 6 GitHub issue/PR/workflow tools | orchestrator |
| `github-code` | 8 GitHub repo management tools | implementer |
| `github-cicd` | 8 GitHub CI/CD tools | devops |
| `github-security` | 4 GitHub security scanning tools | security |
| `research` | web, deepwiki, context7, perplexity | analyst |

**Usage in templates**: Reference with `$toolset:name` in the tools array:

```yaml
tools_vscode:
  - $toolset:editor
  - $toolset:github-research
  - $toolset:knowledge
tools_copilot:
  - $toolset:editor
  - $toolset:github-research
  - $toolset:knowledge
```

The generation script expands `$toolset:` references into individual tools using platform-specific variants when available. Generated agent files contain fully expanded tool lists.

**Platform-specific variants**: Some toolsets differ between platforms. For example, the `editor` toolset includes `vscode` for VS Code but not for Copilot CLI. Define platform variants with `tools_vscode` and `tools_copilot` keys in `toolsets.yaml`.

### Generation Flow

```text
templates/agents/*.shared.md     VS Code source
           |
           v
build/generate_agents.py        Transformation
           |
           +---> src/vs-code-agents/*.agent.md    VS Code output

templates/agents/*.copilot.md.tmpl   Copilot source
           |
           v
build/scripts/build_all.py          Transformation (agent_templates.py, then generate_agents.py)
           |
           +---> src/copilot-cli/agents/*.agent.md  Copilot CLI output
           +---> .github/agents/*.agent.md          Repository Copilot agents

templates/agents/*.claude.md.tmpl    Claude Code source
           |
           v
build/scripts/build_all.py          Transformation (agent_templates.py)
           |
           +---> src/claude/agents/*.md           Claude plugin output
           +---> .claude/agents/*.md              Binplaced install copy
```

### Platform Transformations

The generation script applies platform-specific transformations:

| Feature | VS Code | Copilot CLI |
|---------|---------|-------------|
| Model field | `Claude Opus 4.6 (anthropic)` | Not included |
| Name field | Not included | Required |
| Handoff syntax | `#runSubagent` | `/agent` |
| File extension | `.agent.md` | `.agent.md` |
| Tools array | `tools_vscode` | `tools_copilot` |

### Agent Invocation Syntax

**Templates use `/agent [agent_name]`** as the canonical syntax for agent delegation. The generation script transforms this to platform-specific syntax:

| Platform | Template Syntax | Generated Syntax |
|----------|-----------------|------------------|
| Copilot CLI | `/agent implementer` | `/agent implementer` (unchanged) |
| VS Code | `/agent implementer` | `#runSubagent with subagentType=implementer` |
| Claude Code | N/A (own `*.claude.md.tmpl` templates) | `Task(subagent_type="implementer", ...)` |

Do NOT use `runSubagent(...)`, `Task(...)`, or `#runSubagent` directly in templates. Use `/agent [agent_name]` and let the generator handle transformation.

## Usage

### Generate Platform Files

```bash
# Generate all agents
uv run python build/generate_agents.py

# Preview without writing
uv run python build/generate_agents.py --what-if

# Validate generated files match templates
uv run python build/generate_agents.py --validate
```

### Modify an Agent

**CRITICAL (ADR-109)**: `src/claude/agents/` and `.claude/agents/` are generated. Never hand-edit them. Edit the template and run the build.

For **universal changes** (content that applies to ALL platforms):

1. Edit the VS Code source: `templates/agents/{agent}.shared.md`, or the partial it includes. It drives only the VS Code output.
2. Edit the Copilot template: `templates/agents/{agent}.copilot.md.tmpl`, or the shared `templates/agents/partials/*.mustache` file it includes. It drives `src/copilot-cli/agents` and `.github/agents`.
3. Edit the Claude template: `templates/agents/{agent}.claude.md.tmpl`, or the shared `templates/agents/partials/*.mustache` file it includes
4. Regenerate everything: `uv run python build/scripts/build_all.py`
5. Commit the templates and every generated file together

Skipping step 2 leaves the Copilot output unchanged, and `build_all.py --check` still passes.

For **Claude-specific changes** (MCP tools, Serena integration):

- Edit only `templates/agents/{agent}.claude.md.tmpl` (or its partial), then run step 4 and step 5 above

The pre-commit hook regenerates only after an edit to `agents/*.shared.md` or `platforms/**`. A `.tmpl` or partial edit triggers nothing, so run `build_all.py` yourself. `uv run python build/scripts/build_all.py --check` is the drift gate CI runs.

### Add a New Agent

1. Create `templates/agents/{name}.shared.md`. Put the body in
   `templates/agents/partials/{name}-body.mustache`. In the shared file and both
   `.tmpl` files, write the closing `---`, the `# {Name} Agent` heading, and then
   `{{> {name}-body}}` on its own line. Do not paste the body into the shared
   file: the structural debt ratchet counts the second copy as new debt, and a
   branch cannot raise that ceiling. `scripts/eval/eval-prompt-change.py` does not
   expand partials, so give its `--prompt` the generated file, for example
   `src/vs-code-agents/{name}.agent.md`
2. Define frontmatter with platform-specific tools (use toolset references to reduce duplication):

   ```yaml
   ---
   description: Agent description
   tools_vscode:
     - $toolset:editor
     - $toolset:knowledge
   tools_copilot:
     - $toolset:editor
     - $toolset:knowledge
   ---
   ```

   Or mix toolset references with individual tools:

   ```yaml
   ---
   description: Agent description
   tools_vscode:
     - $toolset:executor
     - web
     - $toolset:github-research
     - $toolset:knowledge
   tools_copilot:
     - $toolset:executor
     - web
     - $toolset:github-research
     - cloudmcp-manager/*
     - serena/*
   ---
   ```

3. Add agent content to the body partial, following existing patterns
4. Add `templates/agents/{name}.claude.md.tmpl` and `templates/agents/{name}.copilot.md.tmpl`. A stem with only one of the two is a configuration error.
5. Run `uv run python build/scripts/build_all.py`
6. Add the reference page `docs/agents/{name}.md`, and update documentation (README.md, CLAUDE.md)

## Drift Detection

Claude agents (`src/claude/agents/`) render from `*.claude.md.tmpl` templates, Copilot agents (`src/copilot-cli/agents`, `.github/agents`) render from `*.copilot.md.tmpl` templates, and VS Code agents render from `*.shared.md`. The three source sets can still diverge in content. To ensure consistency between Claude agents and the generated VS Code/Copilot agents:

### Weekly CI Check

A GitHub Actions workflow runs weekly to detect semantic drift between Claude agents and VS Code agents (which are generated from templates):

- **Schedule**: Monday 9 AM UTC
- **Workflow**: `.github/workflows/drift-detection.yml`
- **Script**: `build/scripts/detect_agent_drift.py`

### Run Locally

```bash
# Check for drift (default 80% similarity threshold)
python3 build/scripts/detect_agent_drift.py

# Get JSON output for tooling
python3 build/scripts/detect_agent_drift.py --output-format json

# Get markdown report
python3 build/scripts/detect_agent_drift.py --output-format markdown

# Use stricter threshold
python3 build/scripts/detect_agent_drift.py --similarity-threshold 90
```

### What Gets Compared

The script compares semantic content in key sections while ignoring platform-specific differences:

**Sections Compared:**

- Core Identity / Core Mission
- Key Responsibilities
- Constraints
- Handoff Options / Execution Mindset
- Memory Protocol
- Analysis Types / ADR Templates

**Ignored (Platform-Specific):**

- Claude Code Tools section
- Tool invocation syntax (`mcp__cloudmcp-manager__*` vs `cloudmcp-manager/*`)
- Frontmatter format differences
- Handoff syntax (`/agent` vs `#runSubagent`)

### Drift Types

| Type | Description | Action |
|------|-------------|--------|
| DRIFT DETECTED | Similarity below threshold (default 80%) | Review and sync content |
| NO COUNTERPART | Claude agent has no VS Code equivalent | Create template or justify exclusion |
| OK | Content is sufficiently similar | No action needed |

### Handling Drift

When drift is detected:

1. Review the GitHub issue created by the workflow
2. Determine if drift is intentional or accidental
3. Either:
   - Update Claude agents to match VS Code/templates
   - Update templates to include Claude improvements
   - Document intentional differences

## Related Documentation

- [ADR-036: Two-Source Agent Template Architecture](../.project-toolkit/architecture/ADR-036-two-source-agent-template-architecture.md) - Operative procedure (superseded in governance by ADR-052, not yet implemented)
- [src/claude/AGENTS.md](../src/claude/AGENTS.md) - Claude agent synchronization rules
- [.vscode/toolsets.jsonc](../.vscode/toolsets.jsonc) - VS Code native toolset definitions
- [CONTRIBUTING.md](../CONTRIBUTING.md) - Full contribution guide
- [build/generate_agents.py](../build/generate_agents.py) - Generation script
- [build/scripts/detect_agent_drift.py](../build/scripts/detect_agent_drift.py) - Drift detection script
- [.github/workflows/validate-generated-agents.yml](../.github/workflows/validate-generated-agents.yml) - CI validation
- [.github/workflows/drift-detection.yml](../.github/workflows/drift-detection.yml) - Drift detection CI

## Template Format

### Frontmatter

Use `$toolset:name` references to reduce duplication (see Toolsets section above):

```yaml
---
description: Brief description of the agent's purpose
tools_vscode:
  - $toolset:editor
  - $toolset:knowledge
tools_copilot:
  - $toolset:editor
  - $toolset:knowledge
---
```

Individual tools can be mixed with toolset references:

```yaml
---
description: Brief description of the agent's purpose
tools_vscode:
  - $toolset:editor
  - web
  - perplexity/*
  - $toolset:knowledge
tools_copilot:
  - $toolset:editor
  - web
  - perplexity/*
  - cloudmcp-manager/*
  - serena/*
---
```

> **CRITICAL:** Use block-style YAML arrays (hyphen-bulleted) for cross-platform compatibility. Inline array syntax `['tool1', 'tool2']` fails on GitHub Copilot CLI with CRLF line endings on Windows. See Session 826 RCA and [rjmurillo/ai-agents#893](https://github.com/rjmurillo/ai-agents/issues/893) for details.

### Required Sections

- `# Agent Name` - Display name
- `## Core Identity` - Role description
- `## Core Mission` - Primary objective
- `## Key Responsibilities` - Numbered list
- `## Constraints` - What the agent should NOT do
- `## Memory Protocol` - cloudmcp-manager usage
- `## Handoff Options` - When to hand off to other agents

See `agents/analyst.shared.md` for a complete example.

---

## Platform Configuration Schema (REQ-003)

`templates/platforms/*.yaml` files declare per-provider substitution rules
consumed by the build pipeline. The schema is governed by
[ADR-006 Amendment 2026-04-28](../.project-toolkit/architecture/ADR-006-thin-workflows-testable-modules.md#amendment-2026-04-28-config-data-exception-for-build-pipelines)
and specified in
[REQ-003-002](../.project-toolkit/specs/requirements/REQ-003-multi-tool-artifact-build.md).

### Provider × Artifact mapping (current state)

| Provider        | agents | skills | commands | rules | hooks | Status |
|-----------------|--------|--------|----------|-------|-------|--------|
| `copilot-cli`   | yes    | yes    | yes      | yes   | yes   | Canonical (REQ-003 M1) |
| `vscode`        | legacy | -      | -        | -     | -     | Header only; artifacts pending |
| `visual-studio` | legacy | -      | -        | -     | -     | Header only; artifacts pending |

`legacy` columns indicate fields preserved under the `legacy:` block for
backward-compat with `build/generate_agents.py` until the new generators
land in REQ-003 M3.

### Adding an artifact type to an existing provider

1. Edit the provider's YAML under `templates/platforms/<provider>.yaml`.
2. Add a stanza under `artifacts:` with the keys defined for that artifact
   type. Allowed keys per artifact:
   - `agents`: `sourceDir`, `outputDir`, `sourceSuffix`, `outputSuffix`,
     `excludeFilenames`
   - `skills`: `sourceDir`, `outputDir`, `mode`, `excludeFilenames`,
     `frontmatterDrop` (applied only on the translated Copilot copy)
   - `commands`: `sourceDir`, `outputDir`, `transform`, `appendFrontmatter`
   - `rules`: `sourceDir`, `outputDir`, `sourceSuffix`, `outputSuffix`,
     `frontmatterRemap`, `frontmatterDrop`, `skipIfNoPathScope`
   - `hooks`: `settingsSource`, `scriptSource`, `outputConfig`,
     `outputScripts`, `eventRemap`, `eventDrop`, `matcherPolicy`,
     `versionField`
3. Path values are repo-relative; absolute paths and `..` traversal are
   rejected (REQ-003-009).
4. No code change is required if the artifact type already exists in the
   build pipeline. The Python generators read the schema directly.

### Validating locally

```bash
uv run python build/scripts/validate_templates_schema.py
# or for a single file:
uv run python build/scripts/validate_templates_schema.py \
    --platform templates/platforms/copilot-cli.yaml
```

Exit codes:

- `0` - all configs valid
- `1` - schema-validation failure (unknown keys, bad values)
- `2` - config error (missing file, parse error, schemaVersion incompat,
  path traversal, anchor/alias detected, file too large)

### CI gating

`validate_templates_schema.py` runs in `validate-generated-agents.yml` when
templates or build inputs change. A failing exit blocks the PR. Treat the
validator as authoritative: fix rejected YAML instead of relaxing the validator
without an ADR amendment.

### Constraints (ADR-006 Amendment Conditions 3 + 7)

- `safe_load` only; no Python tags, no anchors, no aliases.
- Container nesting depth bounded; deeper schemas belong in code.
- Lists of objects limited to 2 keys per object.
- Total file size capped at 200 lines.
- Path values rejected if absolute or containing `..`.
- Audit-policy `pathBlocklist` patterns must compile under `re.compile`.
