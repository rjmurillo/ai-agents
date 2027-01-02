---
name: ai-agents-change-control
description: "Classify a change, map its gates, hold the non-negotiables. Use for `classify this change`. Do NOT use for evidence (use ai-agents-validation-and-qa) or history (use ai-agents-failure-archaeology)."
version: 1.0.0
license: Apache-2.0
metadata:
  distribution: repo-local
  routing:
    role: conditional-adjunct
    invoker: ai-agents-validation-and-qa
    trigger: ai-agents-validation-and-qa points here to learn which gates a change class triggers
    user-facing: false
---

# AI Agents Change Control

<!-- vendor-portability: contributor-facing knowledge pack for the rjmurillo/ai-agents repo itself; intentionally references upstream paths (.agents/, .claude/, scripts/, build/) because its audience is repo contributors, not plugin consumers -->
How a change moves through this repository, and the rules that never bend. This
repo runs verification-based enforcement. Evidence may live in the transcript,
pull request, per-issue handoff, Serena memory, or an optional session log.

Jargon used once: a "gate" is an automated check that blocks progress (commit, push, or merge) until satisfied. A "drift gate" compares generated output trees against their canonical sources. A "canonical source" is the single tree you are allowed to edit; everything generated from it is read-only output.

## Triggers

- `classify this change`
- `what gates does this change trigger`
- `which rules are non-negotiable`
- `why does this gate exist`

## Process

### Phase 1: Classify the change

Every change belongs to at least one class. A mixed change inherits the union of all its classes' obligations. Classify against the working tree, not against your intent: one staged file in a stricter class pulls the whole change up.

Let the script do the lookup. Path globs, classes, and triggered gates live in its `CLASS_MAP` data:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/classify_change.py --repo . --staged; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/classify_change.py --repo . --base origin/main; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/classify_change.py --repo . --map; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

It prints, per path, the classes and the gates, plus the union and any allowlist violation (exit 1). It does not read file contents, so a `.md` file that is really code-adjacent, or a workflow that hides logic, needs your judgment. Unmatched paths report `unclassified`.

What each class obliges beyond its gates:

| Class | Marker or obligation |
|-------|----------------------|
| Docs-only | QA evidence row `SKIPPED: docs-only` (case-insensitive; ADR-034 cites it as the pre-existing pattern) |
| Investigation-only | QA evidence row `SKIPPED: investigation-only`; every staged file inside the allowlist |
| Code | Full QA evidence per `.agents/governance/TESTING-RIGOR.md`; see `ai-agents-validation-and-qa` |
| Plugin content | No manifest edit. The manifests `src/claude/.claude-plugin/plugin.json` and `src/copilot-cli/.claude-plugin/plugin.json` and the root `.claude-plugin/marketplace.json` carry no `version`; Claude Code resolves freshness from the commit SHA (ADR-092). The root `.claude-plugin/plugin.json` was deleted at ADR-109 B6 |
| Git hook configuration | Named-job validation and relevant validator tests |
| Claude lifecycle hook | Both `.claude/settings.json` and `.claude/hooks/hooks.json` are generated. Edit `templates/hooks/settings.tmpl` or `templates/hooks/hooks.json`, then run `uv run python build/scripts/build_all.py` |
| Workflow | No logic in YAML (ADR-006); SHA-pinned actions; run changed workflows before push (AGENTS.md Always list). `SKIP_WORKFLOW_LOCAL_TEST` exists for unrunnable workflows; semantics in `ai-agents-config-catalog` |
| ADR | Fires the `adr-review` debate gate (AGENTS.md "ADR Review": full panel only for executable enforcement or a rule other gates read, else a reduced panel; the debate log is required either way) |
| Governance (`.agents/governance/`) | A change to a rule, exception, owner, or date needs human approval, and a significant one also needs an ADR; a record edit needs June or the factory judge; no auto-merge (ADR-136) |
| Any canonical-source edit | Edit the canonical side; the drift gates (below) must pass |

The OPERATIVE investigation-only allowlist is the enforcement module `scripts/modules/investigation_allowlist.py` (docstring: "Single source of truth for investigation artifact path patterns"; consumed by `validate_session_json.py`, the session skill, and `.github/scripts/validate_investigation_claims.py`). Do not copy its list into notes; ask the module:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/instruments.py --repo . run investigation-allowlist; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

It prints the pattern count, then the display form of each pattern. The module is code, so it wins over the ADR-034 text (`.project-toolkit/architecture/ADR-034-investigation-session-qa-exemption.md`) if they ever disagree. A later change reconciled them.

One staged file outside the enforced list voids the exemption. The session then needs real QA evidence, or you split the work into two sessions.

Special case, generated trees. `src/vs-code-agents/` and `src/copilot-cli/agents/` are generated from `templates/agents/*.shared.md`. The `.github/instructions/` tree and most of `src/copilot-cli/` are generated from `.claude/` sources. Never hand-edit a generated tree; edit the canonical source and regenerate (the operating procedure lives in `ai-agents-generation-and-release`, the seam rationale in `ai-agents-architecture-contract`). The generator enforces one direction itself: `assert_no_claude_writes` in `build/scripts/build_all.py` diffs the `.claude/` tree before and after the run, and any generator write there prints `REQ-003-010 VIOLATION` and exits 2. ADR-108 carves out exactly one class, the template-owned skill files under `.claude/skills/`, which reach the guard as an allowlist. History note: on 2025-12-15 an agent "fixed" a drift failure by editing the canonical source to match the generated output; the commit was reverted. Drift output shows difference, not direction. Always ask which side is canonical before touching either.

### Phase 2: Map the class to its triggered gates

`classify_change.py` (Phase 1) lists the gates for each class. For any canonical-source edit, the drift gates are runnable through the dispatcher:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/instruments.py --repo . list; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/instruments.py --repo . run drift-agents; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/instruments.py --repo . run drift-build-all; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

`drift-agents` runs `build/generate_agents.py --validate`; `drift-build-all` runs `build/scripts/build_all.py --check`. CI runs `generate_agents.py --validate` in `.github/workflows/agent-drift-detection.yml` (line 132) and `build_all.py --check` in `.github/workflows/validate-generated-agents.yml` (line 116), as of 2026-10-31 at 42e409325. `drift-detection.yml` is schedule-only and does not run them. A pass proves the trees match now; it does not tell you which side was right to edit.

There is no commit-message bypass for the agent drift gate. An intentional divergence between a generated agent file and its template goes in `drift-allowlist.json` (under the governance directory) as an entry with an exact repo-relative `path` and a non-empty `reason`. `generate_agents.py --validate` prints each allowed divergence with its reason and rejects an entry missing either field (exit 2). CODEOWNERS names the allowlist, so the entry needs the owner's approval in the PR that adds it. A global bypass reads as the session 1187 escape-hatch abuse pattern (told in `references/incident-history.md`).

### Phase 3: Pass the gates

CI is the gate. Local hooks are fast feedback on changed files, and a developer can skip them (ADR-135). The ladder runs in feedback-cost order: pre-commit, then pre-push, then CI. Run the tests of the code you changed, then push. `uv run python scripts/validation/pre_pr.py` is optional: it runs the gates of the CI job `pre-pr-gates` on demand, and `--quick` skips the slow ones. Local hooks fire only after Lefthook is installed: `uv run --frozen lefthook install --reset-hooks-path`, then verify with `uv run --frozen lefthook check-install`. No hook measures commit or file count anymore (ADR-100 deleted the last advisory); scope markdownlint to changed files only.

The division of labor between hooks and CI, the rules for a change to either, the rungs with their commands, and the scope-explosion story behind the now-deleted commit-discipline caps are in `references/gate-ladder.md`. That file is the one home of the rule. Consult it before your first push in a session.

### Phase 4: Hold the non-negotiables

Check this table before any push. The incident column is the answer to "why"; do not re-litigate settled incidents in PR threads (deep history lives in `ai-agents-failure-archaeology`). If you believe you have new evidence against a rule, propose an ADR, which itself fires `adr-review`.

| Rule | Enforcement mechanism | Incident / rationale |
|------|----------------------|----------------------|
| No new bash scripts; Python for all new scripts | Review + `.claude/rules/universal.md` SHOULD 3 ("MUST NOT create new bash scripts") | ADR-042 (Accepted) |
| No logic in YAML workflows | ADR-006 + `.claude/rules/universal.md` MUST NOT 3 | Workflow YAML cannot be tested locally. Amendment 2026-04-28 allows pure config-data YAML under 7 conditions in `templates/platforms/` and `build/` only; `run:` block logic stays banned |
| No em or en dashes in authored text | `validate_dash_prohibition` (`scripts/validation/checks_dash.py` via `pre_pr.py`) + dash-guard hook; `tests/hooks/fixtures/` exempt | `.claude/rules/universal.md` MUST NOT 4: bot reviewers open one or more threads per dash, every PR |
| SHA-pin all GitHub Actions | Pre-commit hook + workflow validation (`.agents/governance/PROJECT-CONSTRAINTS.md`, the `**Exceptions**: None` line, `SHA-pinned`) | Tags are mutable, so pinning blocks supply-chain tag-moving. Operative rule: pin everything unless a human explicitly approves the GP-006 first-party `actions/*` tag allowance, and disclose the tension in your PR description when you hit it. Fuller writeup in `references/incident-history.md` |
| Generated and released hook artifacts fail closed and loud (ADR-066 D1, ADR-071). Historical carve-out, now moot: the push guards failed open on infrastructure errors by design; the whole family (`push_guard_base.py` and every guard built on it) was deleted under ADR-084, so no live guard claims this exception. A repo-wide audit is tracked separately. Per-family table: `ai-agents-architecture-contract` Phase 3 | `validate_hook_anchoring.py`, runtime-contract tests, named Lefthook jobs, and CI enforcement | the 2026-06-02 customer wedge; policy reversal in the incident history |
| No `version` field in any plugin manifest or marketplace entry | `pre_pr.py` + `validate-plugin-version-bump.yml` | ADR-092: the field pins freshness to a hand-bumped string and conflicts across every concurrent PR (measured at 14 of 22 concurrent PRs) |
| Block-style YAML arrays only in frontmatter | `.agents/governance/PROJECT-CONSTRAINTS.md` (`ADR-040 Amendment`, inline-array ban) | Copilot CLI frontmatter parser fails on CRLF and related formatting: github/copilot-cli#694, linked in PROJECT-CONSTRAINTS.md; ADR-044 |
| Memory-first: retrieval precedes reasoning | AGENTS.md Retrieval section; session-start gates | ADR-106 (supersedes ADR-007): Serena memories are canonical; the supplementary tier it describes was decommissioned, so Serena is the only backend. Search before building; do not re-derive settled decisions |
| "Matches/mirrors" claims must quote the canonical source verbatim | `.claude/rules/canonical-source-mirror.md`; heuristic citation check in `pre_pr.py` | FM-9 confident-incorrectness; the round-cap PR in the incident history |
| No silent defaults | FM-10 detection table (the `## 10. Silent Defaults and Guard-Clause Suppression` section of `.agents/governance/FAILURE-MODES.md`); `taste-lints` and pre-push scans | the verdict-parser PR; incident history |
| Opted-in session-file merge immutability | Retro rule; validate-if-present session validation | Session 1187 (incident history): preserve both historical files and rename the local record |
| No secrets, no force-push, no `--no-verify`, no direct commits to main | `.claude/rules/universal.md` MUST 1, MUST 5, MUST NOT 1, MUST NOT 2 | CI enforces most checks, but a few hook checks have no CI twin, so a skipped hook drops them with no trace |

Escape hatches (env vars, commit markers, skip semantics) exist for several gates. They are deliberately narrow after session 1187, and each is cataloged with its abuse story in `ai-agents-config-catalog`. Do not invent a new one inline; a new flag is itself a governance change.

Six of the table's incidents compress a multi-round failure and are told in full in `references/incident-history.md`: the customer wedge fail-closed reversal, the stale-cache plugin bump, the session 1187 escape-hatch abuse, FM-9 verbatim quoting, FM-10 silent defaults, and the SHA-pinning tension. The other rationale cells are briefer. Read the incident before you argue with its rule.

## Anti-Patterns

| Anti-pattern | Why it fails here |
|--------------|-------------------|
| Editing the canonical side to match a generated tree, to silence a drift gate | Inverts the source of truth (2025-12-15 incident: the source was edited to match generated output; commit reverted). Ask which side is canonical first |
| Adding a drift allowlist entry without a stated reason or code-owner approval | The validator rejects an entry with no reason; an unexplained entry reads as the session 1187 pattern |
| Adding a `version` back to a plugin.json or marketplace entry | The gate fails on the field's presence (ADR-092). Freshness already tracks the commit SHA, so the field only re-creates the merge conflict it was deleted for |
| Adding a fail-open wrapper so a broken hook "does not block anyone" | Rejected pattern (recorded in ADR-071): silent exit 0 disables the hook while looking like success, exactly the customer wedge failure |
| Classifying a mixed session as investigation-only | One staged file outside the ADR-034 allowlist voids the exemption; split the work |
| Fixing a bot-flagged dash or style claim without byte-level verification | Bots false-positive; count the actual bytes before editing (one observed case: an em-dash flag on a line with zero em-dashes) |
| Citing ADR-008/033/035/062 fail-open language for a new hook | Stale; the operative policy is fail-closed and loud (the customer wedge reversal, told in `references/incident-history.md`) |
| Re-arguing a settled non-negotiable in a PR thread | The incident column is the answer; new evidence goes in an ADR, which fires `adr-review` |

## Scripts

| Script | Computes | Does not cover |
|--------|----------|----------------|
| `scripts/classify_change.py` | Class and triggered gates per changed path; allowlist violations. Exit 0 ok, 1 allowlist violated, 2 bad arguments, 3 git failed | File contents, intent, or whether a gate passes |
| `scripts/instruments.py` | Table of the linked checks (drift gates, version-field gate, dash check, citation freshness, allowlist). `list` exits 1 if an instrument file is missing; `run <id>` passes the child exit code through | What each linked check proves beyond its own scope |

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-change-control/scripts/instruments.py --repo . list; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

## Verification

Before you push, confirm:

- [ ] Change classified (Phase 1) and every class obligation from Phase 2 satisfied
- [ ] The tests of the changed code pass locally
- [ ] `uv run --frozen lefthook check-install` exits 0
- [ ] Touched `.claude/`, `src/claude/`, or `src/copilot-cli/`? The matching manifest still carries no `version` field (`instruments.py run plugin-version-absent` exits 0)
- [ ] Touched a canonical generation source? `instruments.py run drift-build-all` and `instruments.py run drift-agents` both exit 0
- [ ] Created or edited an ADR? `adr-review` gate acknowledged
- [ ] No em or en dashes in changed files: `instruments.py run dash-check` exits 0 (scans changed `.md` and `.py` only; check other suffixes by hand)
- [ ] Cited `path:line` references still hold: `instruments.py run citation-freshness` exits 0 (added lines only)

After you push, and before you report done or merge, confirm that the required CI checks are green on the head commit.

## Provenance and Maintenance

Authored 2026-07-03, facts re-verified against the working tree on 2026-10-31 (commit `42e409325`). `.claude/skills/ai-agents-change-control/reverify.json` holds the checkable claims. Check drift with:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_drift.py check --repo . --skills-root .claude/skills --name ai-agents-change-control --require; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

A selected index of the drift-prone cited facts, each with its re-verify command, is in `references/provenance.md`. Update it when you edit this skill or any reference it points to.

Maintenance rule: any edit to a cited ADR status or path invalidates the matching row. Re-run the re-verify command and update the row in the same commit. This file is plugin content, so regenerate the Copilot mirror (`uv run python build/scripts/build_all.py`) in the same commit. No manifest bump: the manifests carry no version (ADR-092).
