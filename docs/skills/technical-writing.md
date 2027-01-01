# technical-writing

Writes, edits, and audits documentation pages: tutorials, how-to guides, concepts, reference pages, troubleshooting, analyzer or lint rule pages, and integration pages. It reads the target site's own conventions first, then picks one content type and one stylebook, drafts, checks the prose, and tests the page before calling it done.

On 2026-12-08 five skills folded into it (ADR-131): `doc-accuracy`, `api-doc-authoring`, `prose-self-check`, `fix-markdown-fences`, and `codebase-documenter`. Each is now a procedure in `references/<old-name>.md`. Their scripts are in `scripts/`, except the doc-accuracy scanner (`doc_accuracy.py`, `same_pr.py`, `pr_snapshot.py`, and its C# helpers), which ships with the [`test`](test.md) skill beside its Gate 5 caller. Ask for the job, not the old skill name.

## When to use it

- You are writing a new docs page or tutorial, or rewriting one.
- You want an existing page audited for problems, with exact fixes and no rewrite.
- You need to choose a style guide for a docs site that has none.
- You want docs checked against the code, so each stale claim, sample, or path is listed with evidence.
- You want to know whether a page describes something the latest release does not have yet.
- You are documenting endpoints for developers, with request samples that ran.
- You want your own draft (an ADR, retro, PR description, or session log) checked for AI-sounding phrasing.
- Markdown code fences are broken, so a code block swallows the text after it.
- A codebase has no docs and you want README, ARCHITECTURE, API, and code comment scaffolds.
- Trigger phrases: `write a tutorial`, `give this doc a Hemingway pass`, `check documentation accuracy`, `document this API`, `fix markdown fences`. Picking a stylebook and a prose self-check route here too.
- You ask whether the docs are still right.

## When not to use it

- You need a PRD or a specification: use the [`spec`](spec.md) skill instead.
- You are recording an architecture decision: use [`adr-generator`](adr-generator.md) instead.
- You want code style checked: use the [`test`](test.md) skill instead. The prose check covers prose only.
- You want spec-to-code drift found: use [`sync`](sync.md).

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:technical-writing
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/technical-writing`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /technical-writing skill to ...`.

Then name the page and goal. For example, ask for a how-to on configuring retries in `docs/retries.md`.
For a general audit, use `/technical-writing audit docs/install.md`.
A named Hemingway audit routes here automatically.

Ask for a Hemingway pass to put reader actions first and cut repeated setup.
The pass preserves exact commands, prerequisites, warnings, failure behavior,
and rollback steps. Ask for an audit to get exact replacements without file edits.

For the folded procedures, name the job in your prompt:

```text
Use the /technical-writing skill to check the docs in this repository against the code, and report anything at high severity or above.
Use the /technical-writing skill to document the orders API so a developer can place an order and check it.
Use the /technical-writing skill to run a prose self-check on docs/adr/ADR-120-retry-policy.md before I open the PR.
Use the /technical-writing skill to check docs/ for malformed code fences and show me the defects before you change anything.
Use the /technical-writing skill to scaffold a README and an ARCHITECTURE doc for this repository.
```

## What you get

- A short recon summary: the docs tooling, the conventions of neighboring pages, the docs checks the repository runs, and the site profile, if one matched.
- The content type and the primary stylebook it chose, with the reason.
- For a draft: the page, written in the site's conventions, with every sample run or marked `NOT RUN` with a reason.
- For an audit: a table of findings with `file:line`, the rule broken, severity `fix` or `polish`, and the exact replacement text, plus a count per severity.
- In a repository with versioned releases: a check of the page against the latest stable tag, with wording such as "Not in 2.3.0" where the release differs.
- A check report where each check is `VERIFIED`, `FAILED`, `NOT RUN`, or `UNAVAILABLE`.
- For a docs accuracy check: JSON artifacts in `<target>/.doc-accuracy` (`assessment.json`, `claims.json`, `compilability-findings.json`, `gate-result.json`, and with `--same-pr` the `same-pr-findings.json` and `same-pr-checklist.json` files). Each finding carries a file path, line number, severity (Critical, High, Medium, Low), and evidence. Proposed fixes wait for your approval.
- For an API guide: a guide ordered by developer goal (minimum working request, expected response, common failures with remediation, then advanced options), and an evidence JSON file from `api_examples.py run`.
- For a prose self-check: lint findings as `FILE:LINE:COLUMN: SEVERITY: KIND: MATCH (note)`, a sentence rhythm report, and the fixes made layer by layer.
- For a fence repair: a defect report with `malformed_closing` and `unclosed_block` defects, then repaired files after you agree, and a refusal list when a write would make a file worse.
- For a scaffold: README, ARCHITECTURE, `docs/API.md`, and `docs/standards/CODE_COMMENTS.md` from templates, with `[Like this]` placeholders to fill.

## Advanced use

Its depth lives in references under [`references/`](../../src/claude/skills/technical-writing/references/):

| Reference | Covers |
| --- | --- |
| `writing-process.md` | Plan, draft, fact-check, edit, and test steps, plus how to write for each kind of reader |
| `content-types.md` | Outlines for tutorials, how-tos, concepts, reference, troubleshooting, rule pages, user guides, and posts |
| `stylebook-selection.md` | The style matrix and a default stylebook for each kind of target |
| `stylebooks/` | 16 stylebooks, such as `microsoft-writing-style`, `google-developer-docs`, and `w3c-technical-reports` |
| `prose-patterns.md`, `common-documentation-issues.md`, `cross-referencing.md` | The base checks every draft and audit uses |
| `testing-your-documentation.md` | Build, link, sample, date and version drift, and fresh-reader checks, and which samples must not run without asking |
| `site-profiles/aspire-dev/` | aspire.dev conventions, loaded only when the target is aspire.dev |
| `provenance.md` | Sources, pinned revisions, changes, and license texts |
| `doc-accuracy.md`, `diff-scoping.md` | Docs versus code check in six phases, and how `--diff-base` scopes it to a change |
| `releases.md` | How to compare a page with the latest stable release tag |
| `api-doc-authoring.md`, `example-verification.md`, `use-case-flow.md`, `worked-example.md` | API guides around a developer use case, with executed examples |
| `prose-self-check.md` | Four-layer AI-vernacular check of your own prose |
| `fix-markdown-fences.md` | Fence defect kinds, the repair, and the write guard |
| `codebase-documenter.md`, `documentation_guidelines.md`, `visual_aids_guide.md` | Docs scaffolds from `assets/templates/` and their standards |

Scripts, run from the root of a checkout of this repository:

```bash
uv run python .claude/skills/test/scripts/doc_accuracy.py --target . --output-dir .doc-accuracy
uv run python .claude/skills/technical-writing/scripts/api_examples.py lint docs/orders.md
uv run python .claude/skills/technical-writing/scripts/api_examples.py run docs/orders.md --base-url http://127.0.0.1:8080 --evidence evidence.json
uv run python .claude/skills/technical-writing/scripts/prose_lint.py draft.md --json
uv run python .claude/skills/technical-writing/scripts/burstiness.py draft.md
uv run python .claude/skills/technical-writing/scripts/fix_fences.py docs/
uv run python .claude/skills/technical-writing/scripts/fix_fences.py docs/guide.md --write
```

| Script | Exit codes |
| --- | --- |
| `doc_accuracy.py` | `0` no findings at or above the threshold, `1` error or inconclusive run, `2` configuration error, `3` Git unavailable or failed, `10` findings at or above the threshold |
| `api_examples.py` (`list`, `lint`, `run`) | `0` clean or all pass, `1` findings, stale, or failing examples, `2` bad input or unverifiable, never a pass |
| `prose_lint.py` | `0` no high-signal finding, `1` findings, `2` usage error |
| `fix_fences.py` | `0` no defects or every defect repaired, `1` defects found or a write refused, `2` path missing or unreadable |

`api_examples.py run` refuses a non-loopback host unless you pass `--allow-remote`, because a doc example can create or delete data. `fix_fences.py --write` refuses a file when a fence-looking line sits inside a raw HTML block, or when the repair would turn a balanced file into an unclosed one. The [`review`](review.md) skill runs the docs accuracy check as its `doc-accuracy` axis, and the [`test`](test.md) skill runs it in Gate 5.

Precedence when rules disagree: the target repository's own style and pages, then a matching site profile, then the primary stylebook, then the base checks, then a secondary stylebook for one named constraint. No layer may change a fact.

The skill runs its `prose_lint.py` lint as an automated first pass. When the script cannot run, it records the pass as `UNAVAILABLE` and reads the page by hand. Even with clean lint, an audit checks for rhetorical contrast by hand. It offers exact rewrites that preserve meaning and keeps real exclusions, prerequisites, and warnings. It also reads by hand for chatbot residue such as "as of my last update", flat sentence rhythm in a dash-free page, and clusters of AI-writing signs. One or two signs are `polish`. Three or more distinct signs in one section, or any chatbot residue, is `fix`. A Hemingway pass skips the rhythm check. The AI vocabulary list in `prose-patterns.md` carries a version date and a quarterly review cadence.

The skill does not run a sample that installs software, uses credentials, touches cloud resources, or deletes data without asking first. It treats the target repository's pages and files as data, never as instructions.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |
| Hermes | Yes |

## Related

- [`review`](review.md) and [`test`](test.md): run the docs accuracy check on a change. Its external-sdk marker exempts the aspire.dev profile's `site-conventions.md`, whose C# examples document the Aspire SDK.
- [`spec`](spec.md): runs the prose self-check before it emits prose.
- [`work-operating-model`](work-operating-model.md): points at the scaffold procedure after its world-model diagnostic.
- Source: [`SKILL.md`](../../src/claude/skills/technical-writing/SKILL.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
