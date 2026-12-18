---
id: ADR-064
status: accepted
date: 2026-12-18
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-064: Retire `.claude/commands/` as a Canonical Authoring Surface; Skills Are the Single User-Invocable Surface

## Status

Accepted. Implemented on 2026-09-08 by issue #5632.

## Date

2026-06-01. Amended 2026-12-15 and 2026-12-18. The 2026-12-18 amendment retires `push-pr` into `ship`. The 2026-12-17 correction to Related Decisions distinguishes the two plugin layouts. The 2026-12-18 correction puts the 1 refused direct probe of the hybrid on the tree that gave it, and cites W2 run 1 and run 2 as unmerged evidence. A second correction of 2026-12-18 gives the count of `Skill` calls for each W2 run, adds the direct file reads of W2 run 2, and states what the default install test catches.

## Context

Claude Code slash commands live as Markdown files under `.claude/commands/*.md`.
Each fires as `/<name>` inside Claude Code. The GitHub Copilot CLI does not read
`.claude/commands/` (or `.github/prompts/*.prompt.md`) to build terminal slash
commands. That translation happens only in IDE chat (VS Code and Visual Studio).
The behavior is documented upstream in
[github/copilot-cli#618](https://github.com/github/copilot-cli/issues/618) and
[github/copilot-cli#1113](https://github.com/github/copilot-cli/issues/1113).

The consequence: a command is Claude-Code-only. The same workflow authored as a
skill (`.claude/skills/<name>/SKILL.md` with `user-invocable: true`) fires as
`/<name>` natively in both Claude Code and Copilot CLI. Two authoring surfaces
exist for the same concept (a user-triggered workflow), and only one of them
crosses the harness boundary. That is information leakage: a single decision
("how does a user invoke this workflow") is encoded in two places that must be
kept in sync, and one of the two silently fails on a supported platform.

This ADR is the first slice of issue #2139. It records the decision to retire
`.claude/commands/` as a canonical authoring surface and to make skills the
single user-invocable surface. It also fixes the naming decision for the
previously-namespaced `pr-quality/*` and `forgetful/*` commands, which is the
blocking question for every migration PR that follows. This ADR makes no code
changes. The migration PRs that depend on it (the skill ports, the generation
pipeline reconciliation, the prohibition guard, and the drift and eval updates)
are out of scope here and tracked separately under issue #2139.

### What Currently Exists

- `.claude/commands/` holds 22 user-invocable command files plus `CLAUDE.md`
  (an auto-generated `claude-mem` context file, not a command) and
  `pr-review-config.yaml` (a config sidecar, not a command):
  - Top-level (11): `build`, `plan`, `research`, `ship`, `spec`, `test`,
    `pr-autofix`, `pr-review`, `push-pr`, `validate-pr-description`,
    `context-hub-setup`.
  - `forgetful/` (4): `memory-explore`, `memory-list`, `memory-save`,
    `memory-search`.
  - `pr-quality/` (7): `all`, `analyst`, `architect`, `devops`, `qa`,
    `roadmap`, `security`.
- `build/scripts/generate_commands.py` bridges commands to Copilot CLI skills
  (REQ-003-001). Its docstring states the transform is intentionally narrow:
  top-level `.md` files only; sub-directories `forgetful/` and `pr-quality/`
  are skipped ("namespaced sub-commands the Copilot CLI runtime cannot model
  today"); `CLAUDE.md` excluded. Result: the 11 namespaced sub-commands are
  unreachable from Copilot CLI today.
- `templates/platforms/copilot-cli.yaml` declares the bridge under
  `artifacts.commands` with `sourceDir: ".claude/commands"`,
  `outputDir: "src/copilot-cli/skills"`, `transform: "command-to-skill"`, and
  `appendFrontmatter: { user-invocable: true }`. This keeps `.claude/commands/`
  as the canonical source.
- The previously-namespaced names overlap semantically with existing surfaces:
  - `pr-quality/{analyst,architect,devops,qa,roadmap,security}` share a stem
    with the same-named review agents under `.claude/agents/`
    (`analyst`, `architect`, `devops`, `qa`, `roadmap`, `security`).
  - `pr-quality/security` also sits near the existing `security-scan` and
    `security-detection` skills and the `security` agent.
  - `forgetful/memory-*` sit near the existing `memory`, `memory-enhancement`,
    `memory-documentary`, and `using-forgetful-memory` skills.
  - Verified at authoring time: none of the 11 namespaced names collide with an
    existing `.claude/skills/<name>/` directory. The conflict is semantic, not a
    directory clash.
- Prior art: ADR-030 (skills-pattern-superiority) establishes that skills give
  direct, scoped tool access with lower overhead than subagents. ADR-044
  (copilot-cli-frontmatter-compatibility) originally constrained frontmatter fields
  Copilot CLI accepted; ADR-094 now governs compatibility via executable
  owners and smoke verification. ADR-012 (skill-catalog-mcp) governs the skill catalog.
  `DESIGN-REVIEW-vscode-copilot-parity-plan.md` lays out the parity plan.

### Historical Rationale

- **Why commands were built this way?** Claude Code shipped `.claude/commands/`
  as the native slash-command surface before Copilot CLI was a target. The
  lifecycle command files (`/spec`, `/plan`, `/build`, `/test`, `/ship`) and the
  PR-quality batch were authored there because that was the only surface that
  fired as a slash command at the time. `/review` is already a skill, not a
  command file.
- **What alternatives were considered?** The `command-to-skill` bridge
  (REQ-003-001) was the first attempt to reach Copilot CLI: keep authoring in
  `.claude/commands/` and generate Copilot skills from it. The bridge works for
  top-level commands but cannot model the namespaced sub-directories, so it
  leaves 11 sub-commands stranded.
- **What constraints drove the design?** Copilot CLI's user-invocable skill
  surface is flat (no sub-directory namespacing). A nested command path
  (`pr-quality/security`) has no Copilot CLI representation that preserves the
  namespace, so the bridge skips it rather than collide a bare `security` skill
  with the `security` agent and the security-scanning skills.

### Why Change Now

- **Has the original problem changed?** Yes. Copilot CLI is now a shipping
  target with its own user-invocable skill surface. A command authored only in
  `.claude/commands/` is, by construction, invisible to half the platforms we
  support. The bridge papers over the top-level case and leaves the namespaced
  case broken.
- **Is there a better solution now?** Yes. Skills with `user-invocable: true`
  fire as `/<name>` in both Claude Code and Copilot CLI. One authoring surface,
  one canonical source, no bridge to keep in sync. ADR-030 already establishes
  the skill as the deeper module.
- **What are the risks of change?** The migration touches the generation
  pipeline (`generate_commands.py`, `generate_skills.py`,
  `templates/platforms/*.yaml`), drift tests
  (`tests/commands/test_lifecycle_command_drift.py`), and spec evals
  (`tests/evals/spec-scenarios.json`). Those are sequenced into later PRs under
  issue #2139. This ADR carries no code blast radius; its risk is limited to
  committing to a naming scheme that the migration PRs must then honor.

## Decision

1. **Retire `.claude/commands/` as a canonical authoring surface.** Skills
   (`.claude/skills/<name>/SKILL.md` with `user-invocable: true`) are the single
   canonical surface for every user-invocable workflow. A workflow that a user
   triggers as `/<name>` is authored as a skill, not as a command.

2. **Prohibit new `.claude/commands/*.md` entries.** No new command files may be
   added. New user-invocable workflows are skills. A prohibition guard that
   blocks new `.claude/commands/*.md` files is in scope for a later migration PR
   under issue #2139; this ADR records the rule the guard will enforce.

3. **`CLAUDE.md` is not a command and is exempt.** `.claude/commands/CLAUDE.md`
   is `claude-mem` auto-generated context. It is relocated or left as context by
   a later PR, never converted to a skill. `pr-review-config.yaml` is a config
   sidecar and is likewise not a command.

4. **Naming decision for the previously-namespaced commands.** Copilot CLI's
   user-invocable skill surface is flat, so the lost sub-directory namespace is
   reintroduced as a hyphenated prefix on the skill name. The skill name carries
   the namespace the directory used to carry:
   - `pr-quality/<name>` migrates to a skill named `pr-quality-<name>`:
     `pr-quality-all`, `pr-quality-analyst`, `pr-quality-architect`,
     `pr-quality-devops`, `pr-quality-qa`, `pr-quality-roadmap`,
     `pr-quality-security`.
   - `forgetful/<name>` migrates to a skill named `forgetful-<name>`:
     `forgetful-memory-explore`, `forgetful-memory-list`,
     `forgetful-memory-save`, `forgetful-memory-search`.
   - Top-level commands keep their bare names (`spec`, `plan`, `build`, `test`,
     `ship`, `research`, `pr-autofix`, `pr-review`, `push-pr`,
     `validate-pr-description`, `context-hub-setup`). `/review` is already a
     skill and is not part of the command migration inventory.

   The `pr-quality-` prefix disambiguates the batch-review entry points from the
   same-named review agents (`analyst`, `architect`, `devops`, `qa`, `roadmap`,
   `security`) and from the security-scanning skills (`security-scan`,
   `security-detection`). The `forgetful-` prefix disambiguates the
   memory-store entry points from the broader `memory` skill family.

5. **Preserve command semantics in skill frontmatter.** When a command migrates
   to a skill, the migration PR carries over `$ARGUMENTS`, `argument-hint`,
   `allowed-tools`, and any `@CLAUDE.md` import. The generated copilot-cli skills
   already model `user-invocable: true` plus `@CLAUDE.md`
   (see `src/copilot-cli/skills/spec/SKILL.md`), so the SKILL.md shape is
   established. ADR-094 assigns executable owners and requires a real-CLI smoke test;
   migration PRs pass that verification.

## Prior Art Investigation

### What Currently Exists

See the Context section above: 22 commands across one top-level set and two
namespaced sub-directories, bridged to Copilot CLI by
`build/scripts/generate_commands.py` (REQ-003-001) under the
`artifacts.commands` stanza of `templates/platforms/copilot-cli.yaml`. The
bridge skips the 11 namespaced sub-commands.

### Historical Rationale

See the Historical Rationale subsection above. `.claude/commands/` predates the
Copilot CLI target; the `command-to-skill` bridge was the first parity attempt
and cannot model namespaced sub-directories.

### Why Change Now

See the Why Change Now subsection above. Copilot CLI is a shipping target;
skills cross the harness boundary and commands do not.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Keep commands canonical, widen the bridge to handle sub-directories | No re-authoring; one transform change | The bridge must invent a flat name for each nested command anyway, so it has to make the same naming decision this ADR makes, then maintain a generator that mirrors it forever; two surfaces still drift | Skills already cross the boundary natively; the bridge is the leaked decision |
| Flatten commands into `pr-quality/` and `forgetful/` skill sub-directories | Mirrors the current directory layout | Copilot CLI's user-invocable surface is flat; sub-directories have no Copilot representation, so the 11 sub-commands stay stranded | Does not solve the parity gap that motivated #2139 |
| Migrate to skills with bare names (`security`, `analyst`, `memory-save`) | Shortest names | `security`, `analyst`, `architect`, `devops`, `qa`, `roadmap` collide semantically with the review agents; `security` also overlaps the security-scanning skills; `memory-*` overlap the memory skill family | Reintroduces the ambiguity the namespace existed to prevent |
| Migrate to skills with `pr-quality-`/`forgetful-` prefixes (CHOSEN) | One canonical surface; native on both harnesses; names carry the old namespace and stay unambiguous | Skill names are longer than the bare command names | The longer name is the cost of a flat namespace; it buys disambiguation that the bare names lose |

### Trade-offs

The prefix scheme trades terseness for disambiguation. `pr-quality-security` is
longer than `security`, but `security` as a flat skill name would sit next to
the `security` agent, the `security-scan` skill, and the `security-detection`
skill, and a user typing `/security` could not tell which they meant. The
prefix encodes the namespace the sub-directory used to carry, so a reader who
learned the `.claude/commands/pr-quality/` layout already knows the
`pr-quality-` prefix means the same thing. This is information hiding by naming:
the namespace decision lives in the prefix, in one place, instead of in a
sub-directory that Copilot CLI cannot read.

## Consequences

### Positive

- One canonical user-invocable surface. A workflow is a skill, full stop. No
  reader has to learn when to author a command versus a skill.
- Native parity on Claude Code and Copilot CLI. The 11 previously-stranded
  namespaced sub-commands become reachable in Copilot CLI once migrated.
- The `command-to-skill` bridge and its generated outputs can be retired by a
  later PR, removing a generator that had to mirror a naming decision by hand.
- The naming decision is fixed once, here, so every migration PR under #2139
  ports against a stable target instead of re-litigating the prefix.

### Negative

- 22 commands must be re-authored as skills across several PRs. This ADR does
  not do that work; it unblocks it.
- Skill names for the previously-namespaced commands are longer than the bare
  command names.
- Until the migration PRs land, `.claude/commands/` still exists and the bridge
  still runs. This ADR records the target state; it does not change runtime
  behavior on its own.

### Neutral

- `CLAUDE.md` and `pr-review-config.yaml` stay where they are; they were never
  commands.
- The lifecycle command files keep their bare names (`/spec`, `/plan`,
  `/build`, `/test`, `/ship`), so muscle memory for those is unaffected.
  `/review` already remains available as a skill.

## Impact on Dependent Components

| Component | Dependency Type | Required Update | Risk |
|-----------|----------------|-----------------|------|
| `.claude/commands/*.md` (22 files) | Direct | Re-authored as `.claude/skills/<name>/SKILL.md` with `user-invocable: true` in later PRs; namespaced names take the `pr-quality-`/`forgetful-` prefix | Medium |
| `build/scripts/generate_commands.py` | Direct | Bridge retired or repointed once skills are canonical | Medium |
| `build/scripts/generate_skills.py` | Direct | Reconciled with the migrated skills | Medium |
| `templates/platforms/copilot-cli.yaml` (`artifacts.commands`) | Direct | `command-to-skill` transform removed or repointed | Medium |
| `src/copilot-cli/skills/` (generated bridge outputs) | Direct | Generated command-bridge outputs removed or repointed | Low |
| Prohibition guard (new, later PR) | Direct | Add a pre-push/CI guard blocking new `.claude/commands/*.md` | Low |
| `tests/commands/test_lifecycle_command_drift.py` | Direct | Re-keyed from command paths to skill paths | Medium |
| `tests/evals/spec-scenarios.json` | Direct | Re-keyed from command paths to skill paths | Medium |
| `CLAUDE.md` "Lifecycle commands" section | Indirect | Updated to reference skills when migration completes | Low |

## Implementation Outcome (2026-09-08)

Recorded when this ADR moved to `accepted` / `implemented: true` under issue
#5632. The sections above are the decision as written on 2026-06-01 and are left
verbatim; this section records where the outcome diverged from it, so a reader
who trusts `implemented: true` is not told to expect something that was never
built.

Four deviations, each verified against the tree rather than the plan:

1. **Step 4 did not run, and will not.** The four `forgetful/*` sub-commands were
   never migrated to `forgetful-<name>` skills. They were retired outright when
   the Forgetful MCP integration was decommissioned under issue #5574, before
   this migration resumed, so by the time step 2 started there was nothing to
   port. `ls .claude/skills/forgetful-*` finds nothing and that is the intended
   end state, not an omission. `tests/skills/test_forgetful_decommission_guards.py`
   is where that decommission is pinned.

2. **The inventory above undercounts.** "Top-level (11)" and "22 commands" were
   measured on 2026-06-01. Three more top-level commands (`checkpoint`, `retro`,
   `sync`) landed between then and the migration, so 14 top-level commands were
   converted, and the total converted is 21: 14 top-level plus the 7
   `pr-quality/*`. The four `forgetful/*` are the difference between that and the
   ADR's 22, minus the three later arrivals. Counts in the Context section are a
   measurement of a commit, not a permanent fact; re-measure rather than trusting
   them.

3. **The naming decision held for everything that shipped.** `pr-quality/<name>`
   became `pr-quality-<name>` and the top-level commands kept their bare names,
   exactly as decided. `/review` was already a skill and was not touched.

4. **Step 7 is narrower than written.** `tests/commands/test_lifecycle_command_drift.py`
   was deleted rather than re-keyed. Its subject was the markdownlint MD041
   exemption that lifecycle *commands* needed because they carry no H1; a skill
   has an H1 by construction and `skill_size.py` plus skillforge already gate the
   shape, so there was nothing left for it to guard and its discovery glob had
   gone empty, which is a vacuous pass rather than a check.
   `tests/evals/spec-scenarios.json` was re-keyed as written.

5. **The migration is not behavior-neutral, and that is the decision.** A Claude
   Code command fires only when typed. A skill can also be invoked by model
   judgment unless it sets `disable-model-invocation: true`. Issue #5632 asserted
   every converted command would carry that key; none of the 21 do, and after the
   `adr-review` debate surfaced the discrepancy the maintainer chose on
   2026-09-08 to leave it that way rather than restore parity. So the parity
   claim in #5632 is struck, not implemented: all 21 converted skills are
   deliberately model-invocable.

   State the cost once, since the record has to carry it. `ship` and `push-pr`
   push commits and open pull requests. `pr-autofix` mutates open PRs and can
   enable auto-merge. Nothing in a skill body distinguishes "the user asked" from
   "the model decided", so the guards that keep those safe are the ones inside
   them (the lease, the live-state gate, the round cap, the completion gate),
   not the invocation surface. The gain traded for it is that the model can reach
   the read-only and advisory skills, `pr-quality-*` among them, on its own
   judgment, which is the routing the skill surface exists for. A later change
   may revisit this per skill; it does not need to reopen this ADR.

## Amendment 2026-12-15: the full plugin stays the default install

Item 5 above allows a later revisit of model invocation. Workstream W4 of the
v0.7.0 gap closure plan did that revisit for the packaging of the whole plugin.
This amendment records the outcome. `evals/reports/packaging-options-2026-12-15/report.md` ("the report" below) holds each measure, its method, and its rows.

### Decision source

The owner chose option A, "Monolith stays default", in decision D5 on
2026-12-15. The answer came through the orchestrator's decision dialog, and an
agent recorded it in this record. The owner saw three options: keep the full
plugin, make a lean variant the default, or split the plugin into a core
plugin plus opt-in packs. The W4 sub-agent recommended a hybrid with 26 listed
skills; the owner did not take it.

The reason on record is the text of option A as the orchestrator relayed it:
no behavior change; chaining is proven; the lean chaining breakage is resolved
by retiring `disable-model-invocation` as a default path; the lean profile
stays opt-in with its limit documented; the hybrid is revisited after W2 run 2
plus a prose-route probe; the overhead per request stays for v0.7.0.
"Chaining is proven" is the wording of the option that the owner chose. It is not a measure of this record: Consequences, Positive, gives the measured scope (accepted `Skill` calls from 3 started skills, `build`, `test`, and `ship`; the chain step of `review` not exercised). The relayed answer holds no other reason. The orchestrator's message is not a file of this repository.
The description of the pull request that adds this
amendment repeats the relayed text, so a reader can open it there.

### Context

- Claude Code lists each model-invocable skill to the model on every request.
  The `project-toolkit` plugin added 6,389 prompt tokens to a request at `9855c58d7d` (2026-12-15), on Claude Code 2.1.346 with `claude-sonnet-5-5`.
  That is about 38 percent on top of the 16,979 tokens of a request with no plugin at `9855c58d7d` (2026-12-15).
- The opt-in lean profile (`scripts/build_lean_plugin.py`) sets
  `disable-model-invocation: true` on every skill. It added 2,437 prompt tokens to a request at `9855c58d7d` (2026-12-15), same host and model.
- With that key set, Claude Code 2.1.346 refuses a `Skill` tool call for the
  skill, and the refusal text tells the model not to do the work another way.
  The host does not refuse every call. Decision 3 gives the measured counts.
- Call steps of the form `Skill(skill="...")` are in 9 files under `src/claude` at `9855c58d7d` (2026-12-15), and they name 25 skills.
- The workflow value runs (W2, PR 8146) are unmerged evidence. Run 1, read at `ab3489087f` (2026-12-15), put the toolkit arm at 1.289 to 1.322 times the tokens of the base arm for each accepted outcome on Claude Code, and the lean arm at 1.064 to 1.101 times. Run 2, the run of record of W2, reads 1.278 to 1.384 and 1.086 to 1.130 at the PR head `ba2e25bb6e` (2026-12-15).
  The band for a tie is 0.6 to 1.667, so each reading is a tie. Both reports are on the PR 8146 branch (`evals/reports/workflow-value-paired-2026-12-15/`), not on `main`: PR 8146 was open, not merged, at head `ba2e25bb6e` (2026-12-15) on 2026-12-18.
- Scope of the measures: each number of this amendment comes from Claude Code.
  No Copilot CLI session ran, by owner ruling, so the overhead of the Copilot CLI tree (64 skills at `9855c58d7d`, 2026-12-15) is not measured.
  An overhead run is one request with a one-line prompt; prompt tokens include cached input; no cost conversion was made.
- Other records: `## Related Decisions` says how this amendment stands to
  ADR-072, ADR-109, and ADR-115. It does not retire ADR-072 Decision 1 as a target state.

### Decision

1. The full `project-toolkit` plugin is the default install for v0.7.0 on the
   Claude Code tree (`src/claude`) and on the Copilot CLI tree
   (`src/copilot-cli`). On Copilot CLI this rests on the tree and its
   marketplace file, not on a measured session. Item 5 stands for the
   model-invocable default. Its permission to revisit per skill without a
   change to this ADR ends here: decision 2 pins the default with a test, so a
   change that hides one skill needs a new amendment.
2. `disable-model-invocation` is retired as a default path. That is the
   owner's wording. Its exact meaning: no `SKILL.md` under `src/claude/skills`
   or `src/copilot-cli/skills` carried the key before this amendment, and none
   may carry it now. `tests/test_default_install_packaging.py` fails when one
   does, with any value and any letter case of the key.
3. The lean profile stays an opt-in build. It is not an install default. Its
   limit, as measured on Claude Code 2.1.346 on 2026-12-15: the host refused
   each `Skill` call for a skill whose slash name the user's message did not
   hold (7 of 7 calls in 2 runs; one of those prompts held the skill id
   `project-toolkit:security-scan` with no leading slash), and it accepted 1 call for a skill whose slash name the user's
   message held (1 run). W2 reports 14 of 15 chained calls refused on its lean arm in run 1 and 5 of 6 in run 2 (unmerged, PR 8146 head `ba2e25bb6e`, 2026-12-15); the one accepted call of each run was `review`, started from `build`. In run 2 the lean `test` runs made no `Skill` call, and 2 of the 3 runs opened a skill file directly (`dx-review` in both, `orphan-ref-validator` in one); the refusal counts do not cover a direct file read.
   The host text tells the model not to do the work another way. No run
   measured what the model does after a refusal.
   `scripts/build_lean_plugin.py --help` and `docs/installation.md` state the limit.
4. A hybrid (hide only the skills that no call step reaches) is reopened when
   both conditions hold: W2 run 2 is merged (PR 8146), and a probe measures
   how often the model follows a prose route to a hidden skill. "Reopened"
   means the question goes back to the owner. The owner set no threshold for
   the probe and no date. A change then needs a new amendment.

A security finding is a separate reason for a new amendment at any time. This
amendment does not bar a later change that hides a skill for a security
reason; it makes that change edit the test of decision 2.

### Options not chosen

Measured on 2026-12-15 on Claude Code 2.1.346 with `claude-sonnet-5-5`, 3 runs for each overhead number, 1 run for each chain count, on trees built from `e5aa2497f9` (2026-12-14).
The chain counts ran on a repository of 3 files, not on the W2 fixture. Scratch scripts built the trees; they are not in this repository, so it cannot rebuild them (the report, Method).

| Option | Overhead per request | Chained `Skill` calls accepted | Why not chosen |
|---|---|---|---|
| Lean default: all 65 skills hidden, at `e5aa2497f9` (2026-12-14) | +2,436 tokens | `test`: 0 of 6; `build` not measured; `ship` made no call (stopped at its detect step) | Each `Skill` call of the `test` run was refused, and the final text of that run reports the verdict ERROR: gate 5 could not complete. The rows do not show the cause |
| Hybrid: 26 skills listed, 39 hidden, at `e5aa2497f9` (2026-12-14) | +3,985 tokens | `build`: 4 of 4; `test`: 5 of 5; `ship` made no call (stopped at its detect step) | 39 skills are hidden from the model. The host refused the 1 direct probe of a hidden skill on this tree (`research`, row `p4-hybrid-leaf` of the report, 1 run on 2026-12-15). No probe measured how often a prose route reaches a hidden skill |
| Hybrid: 49 skills listed, 16 hidden, at `e5aa2497f9` (2026-12-14) | +5,502 tokens | Not measured | Saves 886 tokens of 6,388 |
| Core plugin of 40 skills plus 5 opt-in packs, at `e5aa2497f9` (2026-12-14) | +4,965 tokens for the core; +6,543 with all packs | Not measured | 25 skills leave the default install; the Copilot CLI plugin reference, read on 2026-12-15, names no dependency field |

The full plugin measured +6,388 tokens at `e5aa2497f9` (2026-12-14) in the same runs. That is the same measure as the 6,389 of Context, on the tree of the earlier commit.
The 26 listed skills of the first hybrid are the chain closure: each skill that
holds a call step and each shipped skill that such a step names. So its 9
accepted calls are expected by construction. Its open risk is a prose route
to a hidden skill, which no probe measured.

### Consequences

Positive:

- No install changes behavior. No skill leaves an install.
- No `Skill` call was refused on the full plugin at `9855c58d7d` (2026-12-15): in 1 run each, `build` made 2 calls, `test` made 3, and `ship` made 1, and each was accepted.
  `review` made no `Skill` call in 4 runs on 2026-12-15, so no probe exercised its chain step. The two skills it names carry no key, and one direct call for each was accepted; that shows no refusal, not that `review` chains.
  How often the model follows each call step is not measured. The report, section "Chain probes", holds each run.
- W2 run 1 at `ab3489087f` (2026-12-15) reports 19 of 19 `Skill` calls accepted on its toolkit arm, which is this default install; run 2 reports 22 of 22 at the PR 8146 head `ba2e25bb6e` (2026-12-15). Both runs are unmerged evidence. The 19 calls of run 1 come from a chain probe of 12 runs, on the tree of `e5aa2497f9` (2026-12-14), that started `build`, `review`, `ship`, or `test` by name. The probe is not scored, and its 3 `review` runs made no `Skill` call. In each W2 run, the 250 task runs of that arm on Claude Code hold 1 `Skill` call in total. W2 run 2 closes the task-set half of the W4 done condition when PR 8146 merges.
- One packaging path stays in the generator and in the marketplace files.

Negative:

- The 6,389 token overhead on each Claude Code request stays for v0.7.0.
- This decision forgoes the saving of the hybrid with 26 listed skills until decision 4 reopens the question: 2,403 of 6,388 tokens for each request, about 38 percent, on trees built from `e5aa2497f9` (2026-12-14).
- Neither packaging that the two W2 runs measured is a toolkit win (Context), so
  this decision does not move the v0.7.0 value gate. This record does not
  decide what the release does now that run 2, not merged, also reads a tie.
- No run measured how well the model routes with the 65 skills of `src/claude/skills` at `9855c58d7d` (2026-12-15) listed.
- A user who installs the lean profile gets refused chain calls. The documents
  say so; the build does not prevent the install.
- Security: the exposure that item 5 records does not change. `ship` and
  `push-pr` push commits and open pull requests. `pr`, which holds the
  `pr-autofix` mode that item 5 names, mutates open pull requests and can
  enable auto-merge. Each stays model-invocable on the default install, and
  only the guards inside those skills limit it. The lean profile is not a
  guard for them. It is not the default. It does not stop a call for a skill
  whose slash name the user's message holds, this record does not know why
  the host accepted 1 call of each run on the W2 lean arm (1 of 15, then 1 of 6), and no run measured
  a call for `ship`, `push-pr`, or `pr` on it. A later change that hides one
  of them now edits the test of decision 2.

Known difference: `templates/platforms/cursor.yaml:71` keeps
`disable-model-invocation` in the frontmatter keep list of the Cursor mirror.
No shipped skill source carries the key, so the Cursor tree carries none
today. This amendment does not change that file, and the test of decision 2
does not read the Cursor tree.

Reversibility: this amendment changes no shipped skill and no manifest. A later packaging change needs a new amendment.
`tests/test_default_install_packaging.py` fails when a shipped skill carries `disable-model-invocation` or has no frontmatter that the test can read, when a marketplace file of the two hosts lists a plugin other than `project-toolkit`, and when that entry or the manifest at `<tree>/.claude-plugin/plugin.json` stops installing its whole tree in one of these ways: a changed `source`, a `skills` field, or a changed manifest name.
The test does not count the skills, so it does not catch a skill that leaves a tree.

## Amendment 2026-12-18: `push-pr` retires into `ship`

### Decision source

Richard Murillo chose D20 Option B for issues #7587 and #7588 on 2026-12-17:
retire `push-pr` after PR #8151 settles, and amend this record then.
[ADR-131](ADR-131-skill-catalog-listing-budgets-and-dispositions.md)
Amendment 2026-12-17 records that choice and its routing evidence. PR #8151
merged on 2026-12-18 as `d2a0c27fe5`, which meets the condition.

### Decision

1. `push-pr` leaves the shipped skill set. Its template, every rendered tree,
   and its eval cases are removed. `ship` is the one skill that publishes a
   reviewed branch: it runs its preflight, pushes, and opens or reuses the PR.
   Commit your changes before you run it. No push-only mode replaces `push-pr`.
   This amendment takes stub option A of `.project-toolkit/specs/SPEC-ship-driver.md`,
   delete outright, as the implementation of D20 Option B. The #7581 body says to
   track deletion without a stub. Richard did not rule on the stub separately;
   the agent that shipped #7587 chose option A.
2. The earlier text of this record stays as history. Lines that name
   `push-pr` as a converted skill (Context and Decision), as one of
   two skills that push and open pull requests (Implementation Outcome item 5),
   and in the security bullet of Amendment 2026-12-15 describe the record at
   their dates. From this amendment, `ship` and `pr` are the shipped skills in
   that security bullet that push commits or mutate pull requests.
3. Decisions 1 and 2 of Amendment 2026-12-15 do not change. Each shipped skill
   stays model-invocable, and no shipped skill carries `disable-model-invocation`.
   Retiring a skill does not hide one, so the test of decision 2 needs no edit:
   `tests/test_default_install_packaging.py` passes, 23 of 23, on the
   retirement branch on 2026-12-18.

### Options not chosen

| Option | Pro | Con |
|---|---|---|
| Keep `push-pr` beside `ship` (the 2026-12-08 D2 keep) | No user relearns a command. | Two skills publish a PR, and `push-pr` can skip the `ship` preflight. |
| Keep a stub `push-pr` that hands off to `ship` for one release (stub option B in `.project-toolkit/specs/SPEC-ship-driver.md`) | `/push-pr` still resolves. | The stub stays in every listing and in the Hermes pack budget. |

### Consequences

Positive:

- One skill publishes a PR, and it runs its preflight before the push.
- The `push-pr` entry took 251 characters of the Copilot CLI listing in `src/copilot-cli/skills`. With the `ship` and `github` description edits of ADR-131 Amendment 2026-12-17, the listing falls from 14,709 characters at `d2a0c27fe5` to 14,436 on the retirement branch (2026-12-18).
- The Hermes `delivery` pack drops from 399 to 398 files, one below its budget of 399, on 2026-12-18.

Negative:

- A branch with no review proof cannot be published. `ship` has no push-only or
  skip-preflight mode: `publish` refuses a dirty tree, the base branch, and a
  head with no review proof (`ship_pr.py` module docstring). `--draft` skips
  review proof only for a new draft PR or an open PR the host reports as a draft. A user who pushed with `push-pr` before
  any review now runs `/review` first, or publishes a draft.
- A user who types `/push-pr` gets no skill. The
  [removal notice](../../docs/training/install-on-every-host.md#removed-skills)
  maps it to `ship`, and the install guide moves an old copy aside.
- No run measured routing on the Copilot CLI host (ADR-131 Amendment 2026-12-17).

Neutral: `ship` carries the three `push-pr` behaviors whose tests this change
deletes. `--base` names the target branch (`tests/skills/ship/test_ship_target_branch.py`,
`tests/skills/ship/test_ship_base_arg.py`). On Windows, `prepare` seeds the body
file from the base template (`tests/skills/ship/test_ship_pr.py`, the cases that
take the `windows` fixture). `publish` creates Azure DevOps pull requests
(`tests/skills/ship/test_ship_pr_publish_ado.py`). The deleted
`test_windows_body_fallback.py` read only the `push-pr` template text.

Callers outside this repository that name `/push-pr` were not enumerated.

Reversibility: a revert of the squash merge commit of the retirement pull request restores `push-pr`.
`tests/skills/ship/test_push_pr_retirement.py` then fails until it is removed.

## Implementation Notes

This ADR is the first slice of issue #2139 and ships no code. It unblocks the
migration PRs, each of which is a bounded slice:

1. Author this ADR and fix the naming decision (this PR).
2. Migrate the top-level commands to skills (bare names).
3. Migrate the `pr-quality/*` sub-commands to `pr-quality-*` skills.
4. Migrate the `forgetful/*` sub-commands to `forgetful-*` skills.
5. Reconcile the generation pipeline; retire or repoint the bridge.
6. Add the prohibition guard.
7. Re-key the drift tests and spec evals to skill paths.

Sequencing keeps each PR within the atomic-commit and file-cap boundaries in
`AGENTS.md`. Per the AGENTS.md ADR-review gate, this ADR fires the `adr-review`
skill and reaches Accepted only after consensus.

## Related Decisions

- [ADR-030-skills-pattern-superiority.md](ADR-030-skills-pattern-superiority.md). Skills give scoped tool access with lower overhead than subagents.
- [ADR-094-govern-copilot-cli-compatibility.md](ADR-094-govern-copilot-cli-compatibility.md). Current Copilot CLI compatibility governance.
- [ADR-012-skill-catalog-mcp.md](ADR-012-skill-catalog-mcp.md). Skill catalog governance.
- [ADR-040-skill-frontmatter-standardization.md](ADR-040-skill-frontmatter-standardization.md). Skill frontmatter contract.
- `DESIGN-REVIEW-vscode-copilot-parity-plan.md`. The parity plan this ADR advances.
- [ADR-072-jtbd-plugin-architecture.md](ADR-072-jtbd-plugin-architecture.md). Decision 1 targets a meta-plugin that requires four capability plugins. The 2026-12-15 amendment measured a separate design with a core plugin and five opt-in packs.
- [ADR-109-template-first-plugin-distribution.md](ADR-109-template-first-plugin-distribution.md). Decision 4, one Claude plugin, which Amendment 2026-12-15 keeps.
- [ADR-115-native-plugin-support-per-host.md](ADR-115-native-plugin-support-per-host.md). Decision 6, the Hermes packs, which Amendment 2026-12-15 does not bind.
- [ADR-131-skill-catalog-listing-budgets-and-dispositions.md](ADR-131-skill-catalog-listing-budgets-and-dispositions.md). Amendment 2026-12-17 retires `push-pr`, which Amendment 2026-12-18 here records.

## References

- Issue #2139. Migrate `.claude/commands/` to user-invocable skills for Claude Code + Copilot CLI parity.
- Issue #2137, PR #2138. The `/autofix-pr` to `/pr-autofix` rename; this ADR is the follow-up.
- [github/copilot-cli#618](https://github.com/github/copilot-cli/issues/618). CLI does not surface project prompt/command files.
- [github/copilot-cli#1113](https://github.com/github/copilot-cli/issues/1113). Request for CLI parity with IDE prompt-file behavior.
- `build/scripts/generate_commands.py`. The current command-to-skill bridge (REQ-003-001).
- `templates/platforms/copilot-cli.yaml`. The `artifacts.commands` stanza with `transform: command-to-skill`.

---

**Amended by**:

- 2026-09-09: [ADR-106: Serena-Only Memory Architecture](./ADR-106-serena-only-memory-architecture.md) retires the forgetful backend and its router that this record names. The decision here survives intact. Amended by reference; the body is preserved (PR #5656).
