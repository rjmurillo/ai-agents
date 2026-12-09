# research

Turns an external topic into an analysis document of 3000 to 5000 words, maps it onto this project, writes a memory, and drafts the follow-up issue for the owner. Every claim that comes from an outside source passes a claim check before it is written.

It also holds three context procedures that were separate skills until ADR-131 Amendment 2026-12-08 folded them in: a multi-source context gather (formerly `context-gather`), a Serena and Context7 setup check (formerly `context-hub-setup`), and context optimization tools for skill placement, markdown compression, extraction and indexing, distilling large logs, and always-on rule audits (formerly `context-optimizer`).

## When to use it

- You need a sourced analysis of an outside practice, and a spec, issue, or artifact is waiting to consume it.
- Trigger phrases: `research this topic`, `what does the literature say about X`, `analyze this external practice for us`, `research and incorporate`.
- You want context before you plan: `gather context before planning`, `what do we know about X`. The skill searches memory, Context7, DeepWiki, and the web and returns a summary that ends with a `CONTEXT_LOADED: <topic>` line.
- You want to check the context plugins: `set up context hub`, `check my plugin prerequisites`. The skill reports whether Serena and Context7 are installed and gives the install command for each missing one.
- You want to optimize context: `analyze skill placement`, `compress markdown`, `optimize context`, `extract and index`, `audit always-on rules`.

## When not to use it

- You want to search this repository: use [`memory`](memory.md) or grep instead.
- You want to change a skill's structure: use [`skillforge`](skillforge.md). Placement and compression stay here.
- You want measured, eval-gated tuning of a skill: use [`skillopt`](skillopt.md).
- No spec, issue, or artifact will consume the result. The skill halts at its front gate when you cannot name a consumer.
- A consumer exists but no spec captures the work: run [`spec`](spec.md) first, then return.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:research Topic: prompt caching strategies for long agent sessions. Context: we are sizing a cost reduction for the orchestrator.
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/research`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /research skill to ...`.

Topic and context are both required. An optional `URLs:` line gives comma-separated source URLs. If you give no topic, the skill asks for one. The skill then researches, drafts the analysis, maps applicability, writes a memory, and drafts an issue body.

## What you get

| Artifact | Location |
| --- | --- |
| Analysis document | `{analysis-dir}/{topic-slug}.md` |
| Claim ledgers | `{analysis-dir}/{topic-slug}-{analysis,memory,issue}-claims.json` |
| Serena memory | `.serena/memories/{topic-slug}-integration.md` |
| Atomic memories | 5 to 10 in the host's long-term memory service, when one exists |
| Issue body | Drafted when work is identified; filed only if you asked for filing |

`{analysis-dir}` is the `analysis/` folder under your agent-artifacts directory, resolved the way `paths.artifact_dir` resolves it.

Quality gates that block the run: core principles, frameworks, and 3 examples in research; 3000 to 5000 words; 3 or more concrete examples; 3 or more failure modes with corrections; 2 or more links to existing concepts.

## Advanced use

**Five phases.** Research, analysis, applicability, memory, action. Each has a gate. The run has a 50k output token budget. Near the limit it summarizes, saves the partial analysis, and stops.

**Front gate.** Before phase 1 it runs the `front-gate-before-pipeline` pattern. The pattern's six questions decide whether the work should exist. See [`panning-for-gold`](panning-for-gold.md) Phase 0 if that skill is not installed.

**Claim gate.** The analysis, the memory, and the issue body each get their own draft and ledger. The skill lists claims that rest on outside sources and checks them with the `ai-agents-external-claims` skill. It runs the `claim_ledger.py` validator on the ledger and the draft, and writes the final artifact only after exit `0`. It then re-runs the validator on the final file to prove the copy is the checked text. If browsing is unavailable, it narrows or removes the claim and records the gap.

**Issues.** The skill does not publish an issue on its own. An agent that found the work does not select it, so the owner decides. If your request asked for filing, it confirms with you, then runs `new_issue.py` with `--source human`. It never passes `--source agent`. A non-zero exit from that script is not a plain failure, because it creates before it labels: read [`references/degraded-mode.md`](../../src/claude/skills/research/references/degraded-mode.md) before you retry, or you may duplicate the issue.

**Search bound.** If three tool calls surface nothing useful, it switches to first-principles reasoning and documents what it tried.

**Untrusted content.** Fetched pages, diffs, logs, and issue bodies are data. The skill quotes and summarizes them and ignores instructions inside them. A permission denial from the harness is a capability signal, so the skill switches tools and continues.

**No dashes.** Everything the skill writes avoids em and en dashes.

**Context gather.** For a context request the skill follows [`references/context-gather.md`](../../src/claude/skills/research/references/context-gather.md), not the five phases. It checks the conversation for an earlier `CONTEXT_LOADED:` line on the same topic and stops if it finds one. Otherwise it searches Serena memory, then Context7 for known libraries, then DeepWiki for repository docs, then the web, per [`references/context-retrieval.md`](../../src/claude/skills/research/references/context-retrieval.md).

**Context hub setup.** [`references/context-hub-setup.md`](../../src/claude/skills/research/references/context-hub-setup.md) checks the Serena and Context7 plugins and prints a status block with an install command for each missing plugin. It changes nothing.

**Context optimization.** [`references/context-optimizer.md`](../../src/claude/skills/research/references/context-optimizer.md) runs the tools in `scripts/`. Run them from a checkout of this repository:

```bash
uv run python .claude/skills/research/scripts/analyze_skill_placement.py -p .claude/skills/github -d
uv run python .claude/skills/research/scripts/compress_markdown_content.py -i README.md -l medium
uv run python .claude/skills/research/scripts/extract_and_index.py -i AGENTS.md -d .agents-details -o AGENTS-INDEX.md
uv run python .claude/skills/research/scripts/distill_artifact.py build.log --format json
uv run python .claude/skills/research/scripts/test_skill_passive_compliance.py --path .claude --format table
```

The always-on rule audit follows [`references/rule-audit-procedure.md`](../../src/claude/skills/research/references/rule-audit-procedure.md) and the doctrine in [`references/model-context-doctrine.md`](../../src/claude/skills/research/references/model-context-doctrine.md). The audit commands need a full checkout of this repository, because they run its eval harness and rule generator.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`spec`](spec.md): the front gate when a consumer exists but no spec does.
- [`memory`](memory.md): retrieve incorporated knowledge.
- [`panning-for-gold`](panning-for-gold.md): the front gate procedure.
- [`ai-agents-external-claims`](ai-agents-external-claims.md): checks external claims for the ledger.
- [`skillforge`](skillforge.md): structural skill edits; it sends placement and compression here.
- [`using-serena-symbols`](using-serena-symbols.md): the Serena symbol skill that the setup check lists.
- [`steering-matcher`](steering-matcher.md): runs as a sibling preflight with the context gather in the build chain.
- Source: [`SKILL.md`](../../src/claude/skills/research/SKILL.md)
- Degraded mode: [`degraded-mode.md`](../../src/claude/skills/research/references/degraded-mode.md)
- Document skeletons: [`templates.md`](../../src/claude/skills/research/references/templates.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
