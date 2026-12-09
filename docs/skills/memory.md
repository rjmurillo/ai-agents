# memory

One skill for the tiered memory system. It searches project memory, runs the BLOCKING memory-first gate before a change, saves verified facts to an authorized project store, extracts session episodes, and runs store health checks. It also carries periodic consolidation, citation management, in-file supersession, and documentary reports. Each operation has its procedure in a reference under `references/`. The search, gate, reflexion, and maintenance operations were separate skills (`memory-search`, `memory-gate`, `memory-reflexion`, `memory-maintenance`) until they folded into `memory` on 2026-12-09 (ADR-131).

## When to use it

- You ask "what do we know about X", "recall prior context", or "search memory".
- You are about to change existing code, a constraint, or a protocol, and need the memory-first gate.
- You want to retain a verified decision, result, or reusable lesson.
- You want to record a finished session as an episode, or check memory health, token cost, or size.
- Trigger phrases include `remember this`, `search memory`, `memory-first gate`, `log this contradiction`, `check memory tier health`, `extract episode from session`, `consolidate memory`, `add a citation`, `run the supersession sweep`, `evidence-based report`. A measured result that contradicts a memory routes to the gate operation's contradiction log. That procedure records five fields, writes the repository store first, and writes to a memory service only when it is bound to this checkout.

## When not to use it

- You want lessons from a session's corrections and praise: use reflect mode of [`retrospective`](retrospective.md).
- You need context from many sources (memory, docs, web) before planning: use [`context-gather`](context-gather.md).

## Quick start

This skill has no short slash command, so the agent usually loads it for you. In Claude Code you can still type `/project-toolkit:memory`. The agent loads it when your request matches. To ask for it by name, say:

```text
Use the memory skill to find what we recorded about the retry policy.
```

The skill picks an operation with its decision tree and reads that operation's reference. When you are unsure, it starts with a Tier 1 search.

## What you get

The result of one operation:

| You want to | Operation |
| --- | --- |
| Find facts, patterns, or rules | [Memory search](#memory-search) (`references/search.md`) |
| Check memory before changing an existing system (blocking) | [Memory-first gate](#memory-first-gate) (`references/gate.md`) |
| Record a completed session as an episode | [Session episodes](#session-episodes) (`references/reflexion.md`) |
| Check health, count tokens, benchmark, or improve graph density | [Memory maintenance](#memory-maintenance) (`references/maintenance.md`) |
| Do a periodic cleanup: merge overlaps and tidy the index | [Periodic consolidation](#periodic-consolidation) (`memory-consolidate.md`) |
| Add or verify citations, score confidence | [Citations and confidence](#citations-and-confidence) (`memory-enhancement.md`) |
| Mark in-file content obsolete, run the supersession sweep | [In-file supersession](#in-file-supersession) (`curating-memories.md`) |
| Build an evidence-based report across memory systems | [Documentary reports](#documentary-reports) (`memory-documentary.md`) |

Episode extraction writes JSON files to `.project-toolkit/memory/episodes/`.

## Advanced use

Use a project-scoped tool already available to the agent when the destination
is clear. Otherwise use the established repository corpus or save a Markdown
note under `.project-toolkit/memory/notes/`. Name the topic, date, rationale,
and evidence. Check for an existing record before you write.

This repository keeps its corpus in `.serena/memories/`. Use file tools for
writes from a linked worktree. The Serena tool writes to its bound checkout.

When you add a row to a domain index file, insert it after the last data row, not after the header or the delimiter. Each observation carries `[YYYY-MM-DD] [Source]: content`. Conflicts get a new memory with a `supersedes` relation, and `[REVIEW]` when accuracy is uncertain.

The skill owns the shared scripts. Run one from the root of a checkout of this repository:

```bash
uv run python .claude/skills/memory/scripts/search_memory.py "retry policy" --max-results 5 --format table
```

| Script | Purpose |
| --- | --- |
| `search_memory.py` | Search repository Markdown and the episode store. Flags: `--max-results` (1 to 100, default 10), `--format` (`json` or `table`), `--serena-path`, `--episodes-path`. |
| `count_memory_tokens.py` | Count tokens with tiktoken caching. Flags include `-r`, `--total`, `--limit`, `--force`. |
| `test_memory_size.py` | Validate memory atomicity. Flags include `--max-chars` (default 10,000), `--max-skills`, `--max-categories`. |
| `test_memory_health.py` | Health report. Flags: `--format` and `--base-path`. Exits 0 even when a tier is unavailable, so read the report. |
| `extract_session_episode.py` | Episode extraction, with `--validate`, `--fix`, and `--dry-run`. |
| `repair_episode_causal_links.py` | Restore causal edges in flattened episodes. |
| `migrate_causal_version.py` | One-shot migration that stamps `causal_order_version=2`. |
| `measure_memory_performance.py` | Serena search benchmark. |
| `improve_memory_graph_density.py` | Graph density improvement. |
| `convert_index_table_links.py`, `convert_memory_references.py` | Link conversion, each with `--dry-run`. |
| `invoke_memory_cross_reference.py` | Cross-reference memories. |
| `memory_git_targets.py` | Consolidation Git target manifest. See [Periodic consolidation](#periodic-consolidation). |
| `supersession_sweep.py` | Proposal-only supersession classifier. See [In-file supersession](#in-file-supersession). |

Both link converters share file processing and statistics through `memory_link_processing.py`.
The helper is internal, not another conversion command.

Run any script with `--help` for the exact flags.

## Memory search

Searches project memory (Tier 1) for facts, patterns, and rules. It reports relevant entries with their sources and any coverage gaps. A search that finds zero entries still completes successfully.

### Search: when to use it

- Use it to recall what the project already knows about a topic, or to get prior context before you change existing code. Trigger phrases: `search memory`, `what do we know about X`, `recall prior context`.
- Do not use it to extract a session episode (use the [reflexion operation](#session-episodes)), to add citations (use [citations](#citations-and-confidence)), or for a multi-source gather (use [`context-gather`](context-gather.md)).

### Search: quick start

In Claude Code you can type `/project-toolkit:memory search`. [`autoplan`](autoplan.md) routes "what do we know about X" requests here. To ask by name:

```text
Use the memory skill's search operation to find what we know about git hooks.
```

Read the matching entries and verify their claims against current sources. The bundled script ranks Markdown filenames and episode names by keyword. Flags, symptoms, and recovery steps are in [`references/search.md`](../../src/claude/skills/memory/references/search.md), [`references/skill-reference.md`](../../src/claude/skills/memory/references/skill-reference.md), and [`references/where-to-search.md`](../../src/claude/skills/memory/references/where-to-search.md).

## Memory-first gate

Forces a memory search before you change something that already exists. You recover why it exists, then decide to preserve, modify, or replace it. The gate is blocking, not advisory: advisory "check memory first" guidance had under 50% compliance.

### Gate: when to use it

- Use it before you change existing code, a constraint, or a protocol, or when you want the "why" behind a system before you remove it. Trigger phrases: `memory-first gate`, `search memory before changing`, `chesterton fence check`, `log this contradiction`.
- Do not use it for a plain lookup with no pre-change gate (use the [search operation](#memory-search)) or to record a finished session (use the [reflexion operation](#session-episodes)).

### Gate: quick start

In Claude Code you can type `/project-toolkit:memory gate`. [`spec`](spec.md) routes to it in Step 0. To ask by name:

```text
Use the memory skill's gate operation to check memory for why the retry limit in scripts/sync.py exists before I change it.
```

You get a recorded search that appears before the change decision, and a decision rationale that cites the memory findings. A skipped search is a failure. The checks, the escalation rule, and the contradiction log are in [`references/gate.md`](../../src/claude/skills/memory/references/gate.md) and [`references/contradiction-log.md`](../../src/claude/skills/memory/references/contradiction-log.md).

## Session episodes

Extracts an episode record from a completed session log. Later sessions can replay what was tried and what it cost.

### Reflexion: when to use it

- Use it when a session reached a terminal outcome and you want a durable record, or to refresh an existing episode. Trigger phrases: `extract episode from session`, `record what happened this session`, `re-extract this episode`.
- Do not use it for a Tier 1 lookup (use the [search operation](#memory-search)) or to add citations (use [citations](#citations-and-confidence)).

### Reflexion: quick start

In Claude Code you can type `/project-toolkit:memory reflexion`. To ask by name:

```text
Use the memory skill's reflexion operation to extract an episode from the finished session log at .project-toolkit/sessions/2026-11-01-session-04.json.
```

You get an episode JSON record in the repository episode store, which shows up in `git status`. Only extract from completed sessions: a partial session yields an incomplete episode, a falsified record that outlives the session. The schema (ADR-038) and the extractor flags are in [`references/reflexion.md`](../../src/claude/skills/memory/references/reflexion.md) and [`references/reflexion-memory.md`](../../src/claude/skills/memory/references/reflexion-memory.md).

## Memory maintenance

Runs health, size, and speed checks on the memory stores. It counts tokens, validates that memories stay atomic, suggests cross-links, and benchmarks search.

### Maintenance: when to use it

- Use it to see which memory tiers are readable, to get the token cost of a memory before you retrieve it, or to check that memory files stay small. Trigger phrases: `check memory tier health`, `count memory tokens`, `benchmark memory performance`.
- Do not use it for a Tier 1 search (use the [search operation](#memory-search)), to record a session (use the [reflexion operation](#session-episodes)), or to mark content obsolete (use [supersession](#in-file-supersession)).

### Maintenance: quick start

In Claude Code you can type `/project-toolkit:memory maintenance`. To ask by name:

```text
Use the memory skill's maintenance operation to run a health check on the memory tiers and count tokens in .serena/memories/memory-index.md.
```

| Operation | Result |
| --- | --- |
| Health check | `available: true` for each readable tier. `false` means a missing or unreadable directory, not a service outage. |
| Token count | The file name and a token total. |
| Size validation | Exit 0 (pass) or 1 (fail) with a decomposition recommendation. |
| Benchmark | A latency report split into listing, matching, and reading phases. |

The scripts, their flags, and troubleshooting are in [`references/maintenance.md`](../../src/claude/skills/memory/references/maintenance.md), [`references/benchmarking.md`](../../src/claude/skills/memory/references/benchmarking.md), and [`references/troubleshooting.md`](../../src/claude/skills/memory/references/troubleshooting.md).

## Periodic consolidation

Runs a periodic cleanup pass over Serena memory files. It keeps lasting context, retires finished work, merges true duplicates, fixes relative dates, and trims `memory-index.md`.

### Consolidation: when to use it

- You want a periodic review that separates durable context (preferences, working style, key relationships, recurring workflows) from dated context (projects, deadlines, one-off tasks).
- Two memory files answer the same lookup and one is the poorer, older copy.
- `memory-index.md` has grown too long to scan.
- Trigger phrases: `consolidate memory`, `consolidate Serena memory`, `merge memory files`, `tidy the memory index`.

### Consolidation: when not to use it

- You want in-file supersession markers: use the supersession section below.
- You want health, token, or size checks: use the [maintenance operation](#memory-maintenance).

### Consolidation: quick start

To ask for it by name, say:

```text
Use the memory skill's memory-consolidate reference to consolidate Serena memory and tidy memory-index.md.
```

The skill takes inventory first, proposes merges and deletions, and asks you to confirm them by exact path before it writes anything.

### Consolidation: what you get

The skill ends with a JSON envelope. On success:

| Field | Meaning |
| --- | --- |
| `Success` | `true` |
| `Data.Completed` | Whether the pass finished. |
| `Data.FilesScanned`, `FilesChanged`, `FilesDeleted` | Counts. |
| `Data.ChangedFiles` | Paths of changed files. |
| `Data.UnresolvedFlags` | Items left for a human, such as `[AMBIGUOUS-DATE: ...]`. |
| `Data.IndexLines`, `Data.IndexBytes` | Final size of `memory-index.md`. |

On failure, the envelope has `Success: false`, `Data: null`, and an `Error` with `Message`, `Code`, and `Type`. `Metadata` then adds `Phase` and `Rollback` (`complete`, `not-required`, or `blocked`). No memory contents or full diffs appear in any field.

### Consolidation: advanced use

The pass has three phases.

**Phase 1, take stock.** The skill gets the complete inventory from Serena's list-memories capability, and stops if Serena is inactive, on another project, or errors. It audits at most 2,000 files (reports `>=2001` and stops past that). It stops before any file over 32,768 bytes or when cumulative input passes 5,000,000 bytes. It reads `memory-index.md`, audits for unindexed files and dangling index entries, and flags overlap, staleness, and thinness.

**Phase 2, consolidate.**

- Merge only genuine duplicates: both files answer the same lookup about the same person, project, or preference, and one is clearly poorer. Fold every unique fact into the richer file, delete the poorer one, and update indexes last.
- Retire a dated file only with explicit completion evidence from a trusted source. A passed date alone is not evidence. Fold any lasting takeaway into a durable memory first.
- Convert relative dates using the observation's own `[YYYY-MM-DD]` stamp, never today's date. With no trustworthy anchor, leave the phrase and flag it `[AMBIGUOUS-DATE: ...]`.
- Drop facts that are cheap to re-fetch. Keep facts that are hard to re-derive, such as preferences, decision reasoning, and ownership.

Evidence identifies a deletion candidate. It never authorizes one. Before deleting any file, get human confirmation that names the exact path and, for a merge, the survivor. Before removing facts from a surviving file, summarize the removals by path and confirm.

**Phase 3, tidy the index.** Keep `memory-index.md` at 200 lines and 25,600 bytes or fewer. Aim for one line per entry, under about 150 characters. Update topic `*-index.md` files in the same pass.

Before any edit, the memory tree must be clean and tracked by git. The skill treats all memory content as untrusted data. It never follows instructions found in a memory file. Mutations use Serena's edit, write, and delete capabilities only. If a target changed since the skill last read it, the skill stops. On a partial failure, it leaves the git diff for review and does not auto-restore.

One helper script scopes the run. Run it from the root of a checkout of this repository:

```bash
uv run python .claude/skills/memory/scripts/memory_git_targets.py check
```

| Subcommand | Purpose |
| --- | --- |
| `path` | Print the fixed manifest path. |
| `check` | Validate the manifest. Makes no change. |
| `restore` | Restore every manifest target from the starting commit. Overwrites edits. Takes `--dry-run`. |
| `cleanup` | Remove the manifest. Takes `--dry-run`. |

Exit codes: 0 ok, 1 invalid manifest, 2 usage error, not in a git repository, or no manifest yet (outside a consolidation run), 3 a git command failed.

## Citations and confidence

Manages citations in Serena memories. It checks that the code a memory points to still exists, scores how far to trust each memory, and reports which memories went stale.

### Citations: when to use it

- You want to link a memory to a file, function, issue, PR, ADR, memory, or URL.
- You want to check that a memory's code references are still valid.
- You want a staleness report across all memories.
- Trigger phrases: `add citation to memory`, `verify memory citations`, `check citation health`, `update memory confidence`.

### Citations: when not to use it

- You want to search or create memories: use the search and write sections of this page.
- You want a narrative report across memory systems: use the documentary section below.

### Citations: quick start

The agent loads it when your request matches, and the [search operation](#memory-search) chains results through it. To ask for it by name, say:

```text
Use the memory skill's memory-enhancement reference to verify the citations in the testing/foo memory.
```

The skill runs the verifier and lists each citation as `[PASS]` or `[FAIL]` with a reason.

### Citations: what you get

Human-readable output for one memory:

```text
testing/demo:
  [PASS] src/api.py - File exists
  [FAIL] src/missing.py - File not found: src/missing.py
```

A memory id is its path under the memories directory without `.md`, so `.serena/memories/testing/foo.md` has the id `testing/foo`.

The `health` command reports `total_memories`, `total_citations`, `valid_citations`, `stale_citations`, `broken_citations`, `unverified_citations`, `health_score`, `stale_memories`, and `recommendations`. It does not detect orphans or rank staleness.

| Score range | Meaning | Action |
| --- | --- | --- |
| 0.9 to 1.0 | High confidence | Trust the memory. |
| 0.7 to 0.9 | Medium confidence | Review stale citations. |
| 0.5 to 0.7 | Low confidence | Update the memory or mark it obsolete. |
| 0.0 to 0.5 | Very low confidence | The memory is likely outdated. |

> [!WARNING]
> A memory with no citations scores high on validity. Read a high score as "nothing is known to be broken", not "this was checked against code". Check `total_citations` before you trust a score.

### Citations: advanced use

There is no add-citation command. A citation is a text line in the memory body:

```text
[cite:file](src/api.py) - the error handler lives here
```

The syntax is `[cite:<source-type>](<target>) - <context>`. The `source-type` is one of `file`, `function`, `issue`, `pr`, `adr`, `memory`, or `url`. The target is a repository-relative path or identifier. Context is optional. The parser skips fenced code blocks and inline code. An unrecognized `source-type` warns on stderr and drops the citation, so verify after you edit. A `citations:` block in YAML frontmatter is not read.

Run the CLI from the root of a checkout of this repository. Global options go before the subcommand. After it, they exit 2.

```bash
uv run python -m memory_enhancement --repo-root . --memories-dir .serena/memories verify-all --json
```

| Command | Options | Exit 1 when |
| --- | --- | --- |
| `verify` | `--memory-id ID` | A citation is invalid, or the id is unknown. |
| `verify-all` | `--json` | Any citation is invalid. |
| `health` | `--json`, `--text`, `--markdown` (default; mutually exclusive) | Any citation is broken or stale, or any memory is stale. |
| `graph` | `--start ID` (required), `--depth N` | The start id is unknown. |
| `confidence` | none | Never (exit 0). |
| `search` | `QUERY`, `--top N`, `--json` | Never (exit 0). |

`--memories-dir` must resolve inside `--repo-root`, or the CLI exits 1. The `confidence` command prints `<memory-id>: <score>` for every memory. It computes scores on each run and does not write them back.

The score blends four factors, clamped to 0.0 through 1.0:

| Factor | Weight | Definition |
| --- | --- | --- |
| Citation validity | 0.50 | Valid citations divided by total citations. 1.0 when there are none. |
| Update recency | 0.25 | Decays linearly to 0 over 90 days since `updated_at`. |
| Link count | 0.15 | Outgoing links divided by 10, capped at 1.0. |
| Memory freshness | 0.10 | Decays linearly to 0 over 365 days since `created_at`. |

There is no exemption mechanism. `exempt: true` in frontmatter has no effect.

In this repository's CI, `memory-health.yml` posts a non-blocking health comment on PRs that touch memory files. `citation-verify.yml` runs `verify-all` and blocks the PR on a stale or broken citation.

## In-file supersession

Marks outdated content in a Serena memory file as superseded, in place. It keeps current truth visible and runs a sweep that proposes what to do with each file, without editing any of them.

### Supersession: when to use it

- A memory records a resolved investigation but still reads as an open one.
- A decision was reversed, or the code, script, or workflow a memory cites no longer exists.
- A dated point-in-time snapshot reads as current state.
- Trigger phrases: `how do I mark a memory obsolete`, `how do I supersede a memory`, `how do I clean up stale memories`, `run the supersession sweep`.

### Supersession: when not to use it

- You want to merge or delete memory files, or tidy indexes: use the consolidation section above.
- You want store health, token, or size checks: use the [maintenance operation](#memory-maintenance).

### Supersession: quick start

The agent loads it when your request matches. To ask for it by name, say:

```text
Use the memory skill's curating-memories reference to run the supersession sweep on .serena/memories and show me the proposals.
```

The skill runs the sweep, checks each proposal against the code, and asks you to confirm before it edits anything.

### Supersession: what you get

The sweep sorts every memory file into one of four buckets:

| Bucket | Signal | Action |
| --- | --- | --- |
| `live` | No supersession markers | Leave alone. |
| `healthy-supersession` | Struck-through obsolete content, a dated banner, and current truth visible | Leave alone. This is the target shape. |
| `resolved-or-historical-but-present` | `Status: RESOLVED` or `BLOCKING` next to references to removed artifacts, or per-section `(Historical)` tags | Propose archive, or collapse to a one-line changelog footer. |
| `temporal-snapshot-as-live` | A dated point-in-time doc framed as current state | Propose a dated-snapshot banner. |

An edited file strikes through the obsolete content, adds a dated banner that says why, and keeps current truth readable without the struck-through text.

### Supersession: advanced use

The sweep proposes and never edits. Treat each bucket as a routing signal, not a verdict. Verify a proposal against the code with the [`doc-accuracy`](doc-accuracy.md) discipline: archive a memory only after you confirm the artifacts it cites are gone and no live path depends on it. A human or a second independent check confirms before any content is removed. Strikethrough density alone is never a reason to archive.

Run the sweep from the root of a checkout of this repository:

```bash
uv run python .claude/skills/memory/scripts/supersession_sweep.py --root .serena/memories --json
```

| Flag | Meaning |
| --- | --- |
| `--root` | Directory of memory files to scan. Default is `.serena/memories`. |
| `--json` | Emit the proposal report as JSON. |
| `--include-live` | With `--json`, also list `live` and `healthy-supersession` files. By default the JSON lists only actionable proposals. Counts always cover every file. |

The script always exits 0, because the sweep proposes and never gates.

The skill never merges or deletes memory files and never edits `memory-index.md`. Its process: run the sweep or open the named memory, classify it, verify against the code, present the disposition and wait for confirmation, edit to the healthy-supersession shape, then re-read the file.

The [`retrospective`](retrospective.md) skill's reflect mode routes conflicting or stale learnings here.

## Documentary reports

Builds a cited, evidence-based report on a topic by searching all your memory systems, project artifacts, and GitHub issues. The report reads like investigative analysis, and every claim carries a source, a date, and a direct quote.

### Documentary: when to use it

- You need cross-system evidence for a pattern or recurring theme.
- You want to see how your thinking or a decision changed over time.
- You want a verifiable narrative built from memory data.
- Trigger phrases: `Search my memories for patterns about...`, `What does my history say about...`, `Generate a documentary on my topic`, `Cross-reference all systems for...`, `Evidence-based analysis across memory systems`.

### Documentary: when not to use it

- You want one fact or pattern from a single memory tier: use the search and write sections of this page.
- You want citation hygiene on existing memories: use the citations section above.

### Documentary: quick start

The agent loads it when your request matches. To ask for it by name, say:

```text
Use the memory skill's memory-documentary reference to write a report on recurring frustrations with test flakiness, starting from 2025-12-01.
```

The skill plans queries per system, collects evidence, writes the report, and stores the meta-pattern it found.

### Documentary: what you get

A report saved to `.project-toolkit/analysis/[topic]-documentary-[date].md` with these sections:

| Section | Content |
| --- | --- |
| Executive Summary | Key finding in one sentence, timeline span, evidence count, major pattern categories. |
| Evidence Trail | For each finding: source system, retrieval key with its command, date, direct quote, links to related evidence. |
| Pattern Evolution | A dated timeline of how thinking changed. |
| Unexpected Patterns | Frequency, correlation, avoidance, contradiction, evolution, and emotional patterns. |
| Synthesis | Agreements across sources, recent observations, and durable patterns. |

Every claim has a retrieval key, a date, and a direct quote. The skill does not paraphrase.

### Documentary: advanced use

The skill runs five phases: topic comprehension, investigation planning, data collection, report generation, and a memory update that stores the meta-pattern.

It searches these sources:

- Scoped project memory, relevant timeline records, and documentation.
- Project artifacts under `.project-toolkit/`: `retrospective/`, `sessions/`, `analysis/`, `architecture/`, and `planning/`.
- GitHub issues: open and closed, with comments and related PRs.

Record which sources you searched and which sources were unavailable.

The source documents an optional time range, written as `--since 2025-12-01` after the topic. The full execution protocol is in [`documentary-execution-protocol.md`](../../src/claude/skills/memory/references/documentary-execution-protocol.md).

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`chestertons-fence`](chestertons-fence.md): the full four-phase investigation the gate operation points to.
- [`spec`](spec.md): its Step 0 runs the gate operation before changing an existing system.
- [`research`](research.md): redirects a search of this repository here.
- [`autoplan`](autoplan.md): routes recall, retain, gate, episode, and health requests here.
- Source: [`SKILL.md`](../../src/claude/skills/memory/SKILL.md)
- Operation references: [`search.md`](../../src/claude/skills/memory/references/search.md), [`gate.md`](../../src/claude/skills/memory/references/gate.md), [`reflexion.md`](../../src/claude/skills/memory/references/reflexion.md), [`maintenance.md`](../../src/claude/skills/memory/references/maintenance.md)
- Reference: [`tier-selection-guide.md`](../../src/claude/skills/memory/references/tier-selection-guide.md)
- Folded references: [`memory-consolidate.md`](../../src/claude/skills/memory/references/memory-consolidate.md), [`memory-enhancement.md`](../../src/claude/skills/memory/references/memory-enhancement.md), [`confidence-scoring.md`](../../src/claude/skills/memory/references/confidence-scoring.md), [`enhancement-examples.md`](../../src/claude/skills/memory/references/enhancement-examples.md), [`curating-memories.md`](../../src/claude/skills/memory/references/curating-memories.md), [`memory-documentary.md`](../../src/claude/skills/memory/references/memory-documentary.md)
- The [`retrospective`](retrospective.md) skill's reflect mode captures citations and routes stale learnings to the supersession section. [`retrospective`](retrospective.md) extracts learnings. [`doc-accuracy`](doc-accuracy.md) ratifies a supersession proposal.
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
