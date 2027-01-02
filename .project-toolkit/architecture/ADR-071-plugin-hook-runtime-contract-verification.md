---
id: ADR-071
status: accepted
date: 2027-01-01
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-071: Plugin Hook Runtime-Contract Verification

## Status

Accepted (2026-06-02, six-agent adr-review: 2 Accept, 4 Disagree-and-Commit, 0
Block). The P0 dissent proposed a committed launcher-level fail-open follow-up;
that was subsequently rejected in favor of prevention plus loud failure (issue
#2230 closed addressed-by-prevention), and Decision item 5 records the
fail-closed position, except one advisory `Stop` group (2026-11-04 amendment) and one prompt-preserving `UserPromptSubmit` group (Decision item 5, 2026-11-20). Debate log: `.project-toolkit/critique/ADR-071-debate-log.md`.
The 2026-07-19 amendment review reached consensus with 3 Accept,
3 Disagree-and-Commit, and 0 Block. Its durable record is the dated amendment
section in the same debate log.

**Amended 2026-08-19 (ADR-097): every tool-use gate contract below is retired.**
ADR-097 removed all five tool-call hooks and the generated Copilot dispatcher,
so the matcher, fail-open, fail-closed, shim-count, and timeout-sum contracts
recorded in the 2026-08-11 through 2026-08-19 amendment sections describe code
that no longer exists. Decision item 1 (plugin-root anchoring) still binds every
hook this repository ships on any event and is unaffected. Read the dated
amendment sections as history, not as a contract a future hook inherits. See
the 2026-08-19 amendment section below.

Amended 2026-08-11 (issue #4874): the require-subagent-model gate joined the
consolidated PreToolUse path. The dated amendment section below records the
matcher, fail-open, and fail-closed contract for that gate (debate log:
`.project-toolkit/critique/ADR-068-071-085-metric-refresh-debate-log.md`).
**Retired by ADR-097.**

Amended 2026-08-14 (issue #5013): ADR-085 Decision 7 is the policy authority
for excluding `push_pr_script_identity_guard` from the generated Copilot
inventory only. It records the containment incident, the eligibility test
applied to it, and the eight reintroduction gates. This ADR records only the
derived runtime-contract metrics that follow from that decision: Claude Code
keeps running the guard unchanged in its own canonical dispatch group, and
Copilot excludes it from generation. The dated amendment section below records
the corrected shim count and timeout sum. Debate log:
`.project-toolkit/critique/ADR-068-071-085-5013-debate-log.md`.

Amended 2026-08-18 (issue #5061): `serena_memory_scope_guard` joined the
consolidated PreToolUse path to block a Serena memory write or delete aimed
at a git worktree other than the calling agent's own. The dated amendment
section below records the corrected shim count and timeout sum, and the
host-side matcher union collapsing to no matcher for `PreToolUse`. This
growth meets ADR-068's re-evaluation triggers 2 and 3; issue #5151 tracks
the six-role re-affirmation of the consolidated-dispatcher decision under
this new load, not asserted here. Debate log:
`.project-toolkit/critique/ADR-068-071-5061-debate-log.md`.

Amended 2026-08-18 (issue #5154, landed on `main` independently of #5061
above): ADR-085 section 8 is the policy authority for deleting
`push_pr_script_identity_guard` from both harnesses. Its warrant is the
owner's security judgment about what the guard bounded, not ADR-084's ROI
bar, which `.project-toolkit/architecture/ADR-084-vendored-hook-roi-bar.md ("What this ADR does NOT do")`
forbids using to retire a security control. That deletion supersedes the
2026-08-14 Copilot-only exclusion, so the exclusion is moot on both sides.
This ADR records only the derived runtime-contract metrics that follow. The
dated amendment section below records, for `main` alone at the moment this
amendment landed, the shim count, timeout sum, and matcher union that
resulted; the 2026-08-19 reconciliation paragraph below states what those
numbers became once merged with #5061.

Amended 2026-08-19 (merge of issues #5061 and #5154): the two 2026-08-18
amendments above were authored independently on separate branches against
the same #5013 baseline. Merged, both survive: `serena_memory_scope_guard`
(from #5061) stays registered, and `push_pr_script_identity_guard`,
`markdownlint_guard`, and `markdown_auto_lint` (deleted by #5154) stay
deleted. The merged PreToolUse manifest holds two shims,
`require_subagent_model` and `serena_memory_scope_guard`, summing to 20
seconds of configured timeout (host entry 25 seconds), verified against the
regenerated `src/copilot-cli/hooks/PreToolUse/_manifest.json` and
`src/copilot-cli/hooks/hooks.json` on 2026-08-19. The Copilot host matcher
union for `PreToolUse` stays collapsed to none:
`serena_memory_scope_guard`'s matcher does not reduce to a known Claude core
tool name regardless of which other shims survive, so #5154's `Agent|Task`
narrowing never takes effect on the merged tree. This is a mechanical
composition of two already-reviewed amendments, not a new re-evaluation;
issue #5151 remains the tracker for the outstanding six-role re-affirmation
under the matcher-union loss.

Amended 2026-08-18 (issue #4917), merged onto the #5154 baseline above: the
Serena worktree scope guard's matcher was unanchored (`^serena-`) from its
first commit and never fired on either harness; this amendment records the
anchoring fix (`^mcp__serena__.*$` on Claude, `^serena-.*$` on Copilot) and
the resulting derived shim inventory on top of the post-#5154 baseline. The
dated amendment section below records the corrected contract and metrics.
This bug-fix increment did not receive a fresh six-role adr-review; see the
corresponding ADR-068 amendment for the same scoping note.

Amended 2026-08-19 (three-way merge of issues #4917, #5061, and #5154): the
#4917 paragraph above describes the guard merged onto the #5154 baseline
alone, authored before #5061 had landed on `main`. This amendment
reconciles all three: #4917's anchoring fix and fail-closed contract are
unchanged, but the derived shim inventory now includes
`serena_memory_scope_guard` (from #5061) alongside `serena_worktree_scope`
and `require_subagent_model`. `.claude/hooks/dispatch_groups.json`
registers the worktree guard as `plugin-pretooluse-12-serena_worktree_scope`,
renumbered up from its own branch's `-11-` suffix to avoid colliding with
`plugin-pretooluse-11-serena_memory_scope`, already landed from #5061. The
second 2026-08-19 dated amendment section below records the corrected
three-shim contract and metrics.

## Date

2026-06-02; amended 2026-07-19, 2026-08-11, 2026-08-14, 2026-08-18,
2026-08-19, and 2026-11-04

## Context

The `project-toolkit` plugin ships generated hook configuration to two host CLIs:
`.claude/hooks/hooks.json` (Claude Code, source `./.claude`) and
`src/copilot-cli/hooks/hooks.json` (GitHub Copilot CLI, generated by
`build/scripts/generate_hooks.py`). Each entry invokes a vendored Python script
as a shell command.

A P0 incident (issue #2205, retro
`.project-toolkit/retrospective/2026-06-02-pr-2205-customer-wedge-incident.md`) exposed a
gap. The generator emitted Copilot hook commands as
`python3 -u "./hooks/<event>/<script>.py"` with `cwd: "."`. Copilot CLI runs a
plugin hook with the working directory set to the user's current directory, NOT
the plugin install directory. Every hook failed at launch with "No such file or
directory". The failure occurs at the launcher: `python3` exits before reading
the script, so the in-script fail-open shim the generator injects
(`_wrap_body_in_function`) never runs. The result wedged customer environments;
the only recovery was uninstalling the plugin. The broken form shipped for 33
days across versions 0.3.0 through 0.5.6.

Three properties of this incident make it ADR-worthy rather than a one-off fix:

1. **The runtime contract was undocumented and assumed.** At incident time,
   Copilot CLI's hook working directory and plugin-root variables were absent
   from the public references. The first fix (PR #2205, session 1872) assumed
   `COPILOT_PLUGIN_ROOT` by analogy to `CLAUDE_PLUGIN_ROOT` and shipped it
   unverified. Empirical probing (session 1873) against GitHub Copilot CLI
   1.0.57 and Claude Code 2.1.159 established the behavior. The official
   Copilot CLI changelog now documents the plugin-root variables, and the
   current hook reference defines `cwd` as repository-relative or absolute.
2. **No gate executed the artifact.** Every test validated structure (valid
   JSON, correct event shape, `command` present). The one CI gate that touches
   hooks, `validate-plugin-manifests` (2026-05-05), checks schema, not path
   resolution. Nothing ran a generated hook in the target runtime.
3. **The blast radius is environment-wedging, not feature-degrading.** A hook
   that errors at the launcher can block the host's operation entirely.

This ADR records the verified contract and mandates verification for the class
of artifact, so the same failure cannot recur silently.

## Verified Runtime Contract

Measured empirically (session 1873; probe plugin installed into each CLI, hook
dumped its environment and executed the generated command from a non-plugin
cwd). Recorded in Serena memory `decision-copilot-cli-hook-plugin-root-contract`.

The bullets immediately below are version-scoped to Copilot CLI 1.0.57 and
Claude Code 2.1.159. For current Copilot behavior, read the
[Copilot CLI 1.0.72-1 amendment](#2026-07-19-amendment-copilot-cli-1072-1)
before applying them.

- **GitHub Copilot CLI 1.0.57**: launches a plugin hook with `cwd` = the user's
  working directory. Exports `COPILOT_PLUGIN_ROOT` and a `CLAUDE_PLUGIN_ROOT`
  alias (and a bare `PLUGIN_ROOT`), all set to the plugin install directory
  (the directory that contains `hooks/`). The official changelog now documents
  these variables. On the Linux cloud agent only the `bash` field is honored;
  `powershell` is ignored. On Windows the `powershell` field is used.
- **Claude Code 2.1.159**: launches a plugin hook with `cwd` = the user's
  working directory and exports `CLAUDE_PLUGIN_ROOT` set to the plugin install
  directory.
- **Common failure mode**: a wrong or relative script path fails at the
  launcher, before any in-script fail-open handler executes.

Verbatim measurement (from the probe, recorded in
`decision-copilot-cli-hook-plugin-root-contract`):

```text
EVENT: preToolUse  PWD=/tmp
COPILOT_PLUGIN_ROOT=[/home/.../installed-plugins/_direct/<plugin>]
CLAUDE_PLUGIN_ROOT=[/home/.../installed-plugins/_direct/<plugin>]
PR-form anchored=[${...}/hooks/probe_target.txt] exists=YES
bare ./hooks/probe_target.txt exists=NO
```

### 2026-07-19 amendment: Copilot CLI 1.0.72-1

Isolated `--plugin-dir` probes corrected assumptions that were valid only for
the 1.0.57 and 1.0.58 incident era. The curated EMPIRICAL probe summary for
every probe claim below is
[probe-evidence.md, section 4](../../.claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction).
The official DOCS-SAY sources are pinned in
[official-hook-contracts.md](../../.claude/skills/agent-harness-reference/references/official-hook-contracts.md),
including the
[GitHub Copilot hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)
and a commit-pinned `github/copilot-cli` changelog.

- **EMPIRICAL:** PascalCase PreToolUse matcher `Bash` fired only for Bash;
  nonmatching Edit did not spawn it
  ([curated probe summary](../../.claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction)).
- **DOCS-SAY:** Current native and Claude-compatible hook registrations support
  matchers. The official changelog records matcher fixes across multiple
  releases. These are vendor statements, not probe results.
- **EMPIRICAL:** PascalCase Stop and native `agentStop` each fired once per
  continued prompt leg. SessionEnd fired separately with `reason=complete`
  after each process leg. PascalCase SubagentStop fired after a child. Current
  docs list these compatibility aliases, but the probe conflicts with the docs
  statement that the built-in `general-purpose` agent emits no subagent events
  ([curated probe summary](../../.claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction)).
- **EMPIRICAL:** A Claude top-level
  `{"decision":"approve","reason":"R"}` was ignored by PermissionRequest and
  the tool was denied. Copilot
  `{"behavior":"allow","message":"R","interrupt":false}` approved under native
  and PascalCase registrations. No-output exit 0 denied in noninteractive
  prompt mode. Empty output invokes normal host permission handling; the denial
  is mode-dependent evidence, not an empty-output deny contract
  ([curated probe summary](../../.claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction)).
- **EMPIRICAL:** PreToolUse exit 2 denied and skipped the tool. A
  `timeoutSec: 2` timeout failed open and the tool executed. The old
  timeout-denial statement is HISTORICAL, not the current host contract
  ([curated probe summary](../../.claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction)).
- **DOCS-SAY:** PreCompact exists in the native event set.
  **EMPIRICAL:** Its trigger probe was INCONCLUSIVE
  ([curated probe summary](../../.claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction)).

The original 1.0.57 cwd and plugin-root measurements, and the 1.0.58 payload
casing measurements, remain valid evidence for those versions. This amendment
does not weaken command anchoring, runtime artifact execution, or loud
launcher failure. Those prevention controls still hold.

Current official docs define hook `cwd` as repository-relative or absolute.
The 1.0.72-1 probe did not independently measure the effect of generated
`cwd: "."` for plugin hooks. Generated launchers do not use `cwd` to locate
plugin scripts. They use the documented plugin-root variables.

Copilot parses at most one final JSON document per command hook. The active
observe dispatcher captures nonblank stdout from one successful PostToolUse
shim and emits one `additionalContext` object when captured output exists. It
separates shim output with one blank line, does not preserve per-shim
attribution, and discards partial stdout from failed observers. The vendored
plugin had no active SessionStart,
UserPromptSubmit, PreCompact, PostToolUseFailure, Stop, or PermissionRequest
registration when written (the 2026-11-04 amendment and Decision item 5's 2026-11-20 carve-out each add one). Generator support for those event contracts is dormant and does
not define current runtime behavior. Stderr is not a documented model-context
path. A future `modifiedResult` or pre-structured JSON producer must add an
event-specific merger or remain a direct registration.

This amendment relies on the isolated probe transcript above. It does not
claim that the committed authenticated
`tests/e2e/test_cli_hook_e2e.py` harness was run for these observations.

The 2026-07-22 supply-chain amendment pins the nightly smoke to reviewed Claude
Code and Copilot CLI npm versions. Repository credentials are available only to
the two real-CLI execution steps, never checkout, setup, or npm lifecycle
scripts. Renovate opens non-automerge updates for both pins. A new vendor
release therefore becomes a reviewable top-level version-change event instead
of receiving broad job-scoped credentials during installation. npm still
resolves each package's transitive dependency tree, so the pins are not a full
supply-chain lock.

The current pins are Copilot CLI 1.0.73 and Claude Code 2.1.217, with the
workflow as their authoritative source. Both committed real-CLI smoke files ran
against those versions on 2026-07-22: three Copilot cases and two Claude cases
passed. An uncontrolled Copilot version check auto-updated an exact
`@github/copilot@1.0.73` install to binary 1.0.74-0. A fresh run with
`--no-auto-update` stayed on 1.0.73. The shared smoke helper now inserts that
flag on every Copilot invocation. The empirical transcript is summarized in
`agent-harness-reference/references/probe-evidence.md`.

The plugin-root variables are now an official changelog contract. A future CLI
can still change that contract. If both fallback variables disappear, the bash
form `${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT}}` expands to `/hooks/...` and
fails at the launcher. Anchoring remains necessary but not sufficient. Static
validation and the no-auth runtime test catch artifact path defects under the
simulated contract. Only an executed real-CLI smoke detects vendor launcher
drift. An escaped launcher failure stays loud. Decision item 4 re-verifies on a
material CLI version change.

### 2026-08-11 amendment: require-subagent-model gate (issue #4874)

The consolidated PreToolUse dispatcher keeps a bounded host-timeout residual.
The host owns the aggregate timeout, and the measured 1.0.72-1 host fails open
after a timeout. Since issue #4706 each timed gate shim runs in a child
process and a shim timeout denies, so the unbounded-hang residual is limited
to the dispatcher process itself. After the 2026-07-22 hook purge, the issue
#4764 identity gate, and the issue #4874 sub-agent model gate, the active
manifest contains three shims with 110 seconds of configured timeout. The
generated host entry requests 115 seconds, including five seconds of
dispatcher headroom. The require-subagent-model script fails open on its own
internal errors (issue #4672 rationale, recorded in the script header), and
that guarantee holds end to end on the repository-local `.github/hooks` path
and on the Claude plugin path. On the Copilot plugin path the generated matcher shim inherits the source
hook's fail-open policy for malformed stdin and missing tool names. A timed
shim overrun still denies (#4706). The recorded Copilot plugin contract is
therefore deny on timeout, allow on malformed input, and allow on the script's
own internal failures. The Claude plugin path has no
generated shim and no per-shim timeout: the host matcher filters, the script
runs directly, and its fail-open covers malformed input there too (measured:
malformed stdin exits 0; the group's 60-second host entry is the bound). The generated host matcher union
now includes `Agent` and `Task` alongside the Bash forms; empirical matcher
probes cover only `Bash`, so Agent and Task host-matcher behavior is unprobed.
The shim self-filter repeats the `^(Agent|Task)$` test against the payload
tool name. The canonical script also accepts the native lowercase `task`
spelling, but on the plugin path the shim filters lowercase out before the
script runs; the spelling is reachable only through the repository-local
`.github/hooks` registration, which is also the only carrier under cloud agent
(installed plugins do not load there). A lowercase matcher variant was built,
measured, and rejected: a runtime-name token the generator cannot reduce to a
Claude tool name drops the host-level matcher entirely, which respawns the
dispatcher on every tool call (the #3075 regression). The residual is a host
that fails to map `task` to `Agent` in a PascalCase payload, which no probe
has observed and the documented contract forbids. The probe tested only 2
seconds. No evidence shows whether the host grants, caps, or enforces 115
seconds.

### 2026-08-14 amendment: push-pr identity guard excluded from Copilot generation (issue #5013)

ADR-085 Decision 7 is the policy authority for this exclusion. It records the
containment incident, 127 unrelated Bash denials over more than 21 minutes
caused by the guard's broad `Bash` registration combined with the Copilot
dispatcher's timed child-process deny, the eligibility test applied to the
exclusion, and the eight reintroduction gates. This ADR records only the
derived runtime-contract metrics that follow from that decision.

Issue #5013 excluded `push_pr_script_identity_guard` from the generated
Copilot inventory only. `.claude/hooks/dispatch_groups.json` marks that
group `copilotExclude: true`. The same file still lists the guard in Claude
Code's canonical dispatch group, and `.claude/hooks/hooks.json` still
registers that group. Copilot excludes the guard from generation entirely;
no replacement producer runs there. The active Copilot PreToolUse manifest
now contains two
shims, `markdownlint_guard` and `require_subagent_model`, summing to 100
seconds of configured timeout. The generated host entry requests 105 seconds,
the same five seconds of dispatcher headroom as before. The
require-subagent-model fail-open and fail-closed behavior recorded in the
prior amendment is unchanged; only the Copilot-side shim count and timeout sum
moved. The dispatcher, its matcher union, and its per-event mode contract are
unchanged. This is a scoped runtime-contract update that follows from ADR-085
Decision 7, not a re-evaluation of the verified runtime contract established
above. Debate log: `.project-toolkit/critique/ADR-068-071-085-5013-debate-log.md`.

### 2026-08-18 amendment: Serena memory worktree-scope guard (issue #5061)

Issue #5061 added `serena_memory_scope_guard` to the consolidated PreToolUse
path, to block a Serena memory write or delete aimed at a git worktree other
than the calling agent's own. The active Copilot PreToolUse manifest now
contains three shims, `markdownlint_guard`, `require_subagent_model`, and
`serena_memory_scope_guard`, summing to 110 seconds of configured timeout.
The generated host entry requests 115 seconds, the same five seconds of
dispatcher headroom as before.

The new gate's matcher,
`mcp__serena__(write|delete)_memory|serena-(write|delete)_memory`, is a
runtime-name token the generator cannot reduce to a documented Claude core
tool name. Per the residual named in the 2026-08-11 amendment above, this
drops the host-level matcher entirely: this is the #3075 regression the
lowercase-`task` variant was rejected to avoid, now occurring for a different
reason. The generated host entry for `PreToolUse` therefore carries no
`matcher` field, where it previously carried `Bash|Agent|Task`. The
dispatcher now spawns on every Copilot tool call, not only Bash and
Agent/Task calls, and every matched call starts the dispatcher plus three
children instead of two. `require_subagent_model` and `markdownlint_guard`
carry their own in-process matcher check independent of the host union
(Decision point 2: "the retained generated shims remain the final matcher
authority and self-filter in process"), and neither shim's code changed in
this amendment, so that self-filtering is unaffected by this diff; this
amendment is not a new verification of it. Only the host-side
spawn-avoidance optimization is lost. The require-subagent-model and
markdownlint-guard fail-open and fail-closed behavior recorded in the prior
amendments is unchanged; only the Copilot-side shim count, matcher union,
and timeout sum moved. This is a scoped runtime-contract update, not a new
verification of `serena_memory_scope_guard`'s own gate decisions, which
belong to the guard's own tests.

Two alternatives to consolidating this gate were considered and set aside.
A direct, non-consolidated Copilot host entry for `serena_memory_scope_guard`
alone was not adopted: Decision point 2's reducibility rule applies to any
matcher regardless of consolidation, so a standalone entry would also emit no
host matcher for this MCP-tool pattern and would not avoid the regression it
was meant to solve. Full exclusion from the generated Copilot inventory,
matching the issue #5013 precedent for `push_pr_script_identity_guard`, was
also not adopted: that guard has no in-repo direct-registration fallback and
#5013 accepted zero Copilot coverage for it after a specific containment
incident (ADR-085 Decision 7); excluding `serena_memory_scope_guard` the same
way would leave Copilot sessions with no protection against the exact
cross-worktree write bug issue #5061 fixes, which this ADR does not treat as
an acceptable trade for the spawn-cost regression. A six-role adr-review
re-affirmation of the consolidated-dispatcher decision under the lost host
matcher union is not recorded as part of this amendment; issue #5151 tracks
it, including a from-scratch quantification of the frequency and latency
cost, which this amendment states qualitatively but does not measure. Unlike
the 2026-08-11 (#4874) and 2026-08-14 (#5013) firings of the same triggers,
which each closed with a same-change re-affirmation, this amendment defers
it to #5151 instead.

### 2026-08-18 amendment: push-pr identity guard deleted from both harnesses (issue #5154, landed on `main` independently of #5061 above)

ADR-085 section 8 is the policy authority for the deletion. It records the
owner's classification of the disposition as deleted under section 7's
reintroduction gate 8, and it rests that classification on the owner's
security judgment about the guard's threat model, not on ADR-084's ROI bar:
`.project-toolkit/architecture/ADR-084-vendored-hook-roi-bar.md ("What this ADR does NOT do")` forbids using
that bar to retire a security control, and section 8 complies by changing the
warrant. Section 8 also records the measured 102 ms per-Bash-call cost as
context, notes that the figure is not reproducible once the dispatch group is
deleted, and records that the server-side
`.github/workflows/pr-validation.yml` gate catches the outcome, not the
execution, and reaches no plugin consumer because `.github/workflows/` sits
outside the vendored plugin surface. This ADR records only the derived
runtime-contract metrics that follow from that decision.

Issue #5154 deleted `push_pr_script_identity_guard` from both harnesses. The
change deleted `invoke_push_pr_script_identity_guard.py`, its nine
`_push_pr_guard_*` companion modules, and dispatch group
`plugin-pretooluse-9-push_pr_script_identity` from `.claude/hooks/hooks.json`
and `.claude/hooks/dispatch_groups.json`. Nothing runs the guard now, so the
2026-08-14 Copilot-only exclusion is moot: no
`copilotExclude` field survives it, and Claude Code stops running the guard
too. The same change deleted `markdownlint_guard` (PreToolUse, matcher
`Bash(git push*)`) and `markdown_auto_lint` (PostToolUse, matcher
`^(Write|Edit)$`) under ADR-085 sections 9 and 10, a placement judgment that
moves markdown linting to Git hooks rather than an ROI veto, so
`require_subagent_model` is the only surviving vendored hook.

The derived metrics move as follows. The active Copilot PreToolUse manifest
contains one shim, `require_subagent_model`, with 10 seconds of configured
timeout. The generated host entry requests 15 seconds, keeping the same five
seconds of dispatcher headroom. The generated host matcher union narrows to
`Agent|Task`; no Bash form remains in it, so a Copilot Bash call no longer
reaches this dispatcher at all and the unprobed Agent and Task matcher
behavior recorded in the 2026-08-11 amendment becomes the only matcher path
in service. PostToolUse leaves the generated tree entirely: the event has zero
shims, and the generator removes its directory and its `hooks.json` entry, so
the observe-mode merger has no active producer on either harness.

The require-subagent-model fail-open and fail-closed contract recorded in the
2026-08-11 amendment is unchanged: deny on a timed-shim overrun, allow on
malformed input, allow on the script's own internal failures. No probe has
measured whether the host grants, caps, or enforces the requested 15 seconds;
the 1.0.72-1 probe tested 2 seconds. This is a scoped runtime-contract update
that follows from ADR-085 section 8, not a re-evaluation of the verified
runtime contract established above.

The derived metrics in this section describe `main` alone at the moment this
amendment landed, without issue #5061. The 2026-08-19 reconciliation section
below states what they became once merged with #5061, further updated by
the second 2026-08-19 reconciliation section that follows it, which also
folds in issue #4917.

### 2026-08-19 reconciliation: merging issues #5061 and #5154

The two 2026-08-18 amendments above were authored independently on separate
branches against the same 2026-08-14 (#5013) baseline: #5061 added
`serena_memory_scope_guard`, and #5154 deleted `push_pr_script_identity_guard`,
`markdownlint_guard`, and `markdown_auto_lint`. Neither amendment's derived
metrics describe the tree once both land together. Merged, both changes
compose: `require_subagent_model` and `serena_memory_scope_guard` both
survive, and the three hooks #5154 deleted stay deleted regardless of #5061
having touched neighboring dispatch groups in the same file. This is a
mechanical composition of two already-reviewed decisions, not a new
re-evaluation of either.

The merged active Copilot PreToolUse manifest contains two shims,
`require_subagent_model` and `serena_memory_scope_guard`, summing to 20
seconds of configured timeout. The generated host entry requests 25 seconds,
the same five seconds of dispatcher headroom as before. Verified against the
regenerated tree on 2026-08-19:
`src/copilot-cli/hooks/PreToolUse/_manifest.json` lists both shims with a
combined 20-second timeout, and `src/copilot-cli/hooks/hooks.json` requests
`timeoutSec: 25` on its one `PreToolUse` entry.

The generated host matcher union stays collapsed to no matcher, unchanged
from the 2026-08-18 (#5061) amendment: `serena_memory_scope_guard`'s matcher
does not reduce to a documented Claude core tool name regardless of which
other PreToolUse shims are registered alongside it, so #5154's `Agent|Task`
narrowing (recorded above for `main` alone) never takes effect on the merged
tree. Every Copilot PreToolUse-eligible tool call still spawns the
dispatcher, which now starts two timed children (`require_subagent_model`
and `serena_memory_scope_guard`), three process starts total, down from
three children under #5061 alone because `markdownlint_guard` no longer
exists to spawn a third.

PostToolUse stays out of the generated tree: #5154's deletion of
`markdown_auto_lint` is unaffected by #5061, which never touched PostToolUse.

The require-subagent-model and serena_memory_scope_guard fail-open and
fail-closed contracts recorded in their own amendments are unchanged; only
the Copilot-side shim count, matcher union, and timeout sum moved. This is a
scoped runtime-contract update, not a new verification of either guard's own
gate decisions, and not the six-role re-affirmation issue #5151 tracks for
the consolidated-dispatcher decision under the matcher-union loss.

### 2026-08-19 reconciliation: merging issue #4917 into the #5061+#5154 tree

Issue #4917 was authored independently, the same day as #5061 and #5154, on
a third branch against the same 2026-08-14 (#5013) baseline: it added the
Serena worktree scope guard, `serena_worktree_scope`. This section folds
that guard into the tree the reconciliation above already merged. This is a
three-way mechanical composition of three already-reviewed decisions, not a
new re-evaluation of any of them.

The guard was registered from its first commit with an unanchored matcher,
`^serena-`. A native PreToolUse matcher compiles as `^(?:PATTERN)$`, so the
unanchored form matched only the literal string "serena-" and never fired
for a real tool name on either harness; the Copilot shim generator likewise
classifies a pattern lacking a trailing `$` as a bare literal tool name, not
a regex, so it never fired there either. The guard's blocking property
(deny a Serena write when the active worktree differs from the session's
project root) did not exist in the field until this amendment. The fix
anchors both matchers: `^mcp__serena__.*$` on the Claude side and
`^serena-.*$` on the Copilot side, matching each harness's actual Serena
MCP tool-name convention (`mcp__serena__<tool>` versus `serena-<tool>`,
confirmed against this repository's existing `mcp__serena__write_memory`
PostToolUse registration and against session-log evidence of Copilot's
`serena-*` naming), and adds `_normalize_tool_name()` so one script body
resolves either prefix to the same bare-name write-tool check. The guard
itself now has a real (previously nonexistent) fail-closed contract: it
denies (exit 2) on scope mismatch and on an undeterminable Serena project
root, and allows (exit 0) on scope match, on a read-only tool, and when the
CWD git toplevel cannot be determined.

`.claude/hooks/dispatch_groups.json` registers `serena_worktree_scope` as
`plugin-pretooluse-12-serena_worktree_scope`, renumbered up from the `-11-`
suffix used on its own branch: `plugin-pretooluse-11-serena_memory_scope`
had already landed on `main` from #5061 by the time this merge occurred.
The renumbering changes only the manifest key, not the guard's matcher or
contract.

The merged active Copilot PreToolUse manifest contains three shims,
`require_subagent_model`, `serena_memory_scope_guard`, and
`serena_worktree_scope`, summing to 30 seconds of configured timeout. The
generated host entry requests 35 seconds, the same five seconds of
dispatcher headroom as before. Verified against the regenerated tree on
2026-08-19: `src/copilot-cli/hooks/PreToolUse/_manifest.json` lists all
three shims with a combined 30-second timeout, and
`src/copilot-cli/hooks/hooks.json` requests `timeoutSec: 35` on its one
`PreToolUse` entry.

The generated host matcher union stays collapsed to no matcher:
`serena_worktree_scope`'s Copilot-side matcher (`^serena-.*$`) is, like
`serena_memory_scope_guard`'s, a pattern that does not reduce to an
alternation of known Claude tool names, so it does not change the
already-collapsed union. Every Copilot PreToolUse-eligible tool call still
spawns the dispatcher, which now starts three timed children, four process
starts total, up from three under the #5061+#5154-only tree.

On the Claude side, `serena_worktree_scope`'s matcher (`^mcp__serena__.*$`)
is a strict superset of `serena_memory_scope_guard`'s
(`^(mcp__serena__(write|delete)_memory|...)$`): a `write_memory` or
`delete_memory` call now matches both Claude-side groups and runs both
guards in sequence via their own host entries, not one. No two Claude-side
matchers overlapped before this merge; each PreToolUse group previously ran
at most once per call.

The require-subagent-model, serena_memory_scope_guard, and
serena_worktree_scope fail-open and fail-closed contracts recorded in their
own amendments are unchanged; only the Copilot-side shim count, matcher
union spawn count, and timeout sum moved, plus the Claude-side matcher
overlap noted above. This is a scoped runtime-contract update, not a new
verification of any guard's own gate decisions, and not the six-role
re-affirmation issue #5151 tracks for the consolidated-dispatcher decision
under the matcher-union loss.

### 2026-08-19 amendment: every tool-use runtime contract retired (ADR-097)

**Every gate contract recorded in the amendments above is retired.** ADR-097
removed all five registered tool-call hooks and, with them, the generated
Copilot dispatcher itself. The subjects those contracts described no longer
exist in the tree.

Specifically retired, not merely superseded:

- The **2026-08-11 amendment** (issue #4874) recorded the require-subagent-model
  gate's matcher, fail-open, and fail-closed contract. That gate is deleted;
  the contract describes nothing.
- The **2026-08-18 amendment** (issue #5061) recorded `serena_memory_scope_guard`'s
  contract and the `PreToolUse` matcher-union collapse. Both that guard and
  `serena_worktree_scope_guard` are deleted, and the union collapse they caused
  is gone with them.
- The **2026-08-19 reconciliations** recorded shim counts, spawn counts, and
  timeout sums for the merged `PreToolUse` group set. All are now zero:
  `.claude/hooks/hooks.json` and `src/copilot-cli/hooks/hooks.json` both carry
  `"hooks": {}`, and no `_dispatch.py`, `_bootstrap.py`, or `_manifest.json`
  ships under `src/copilot-cli/hooks/`.

What this ADR still governs, unchanged: **Decision item 1**, the plugin-root
anchoring invariant. It binds any PLUGIN hook command shipped in
`.claude/hooks/hooks.json` or the generated Copilot artifact.
`scripts/validation/validate_hook_anchoring.py` still enforces it and now
treats zero registered hooks as a valid anchored state, while keeping a
missing file, unparseable JSON, or a malformed `hooks` mapping fail-closed.
That validator does not inspect `.claude/settings.json` at all: its Claude-side
check (`_CLAUDE_REL`) reads only `.claude/hooks/hooks.json`. The two
`SessionStart` dispatch groups in `.claude/settings.json`
(`sessionstart-1-context_loader`, `sessionstart-2-checkout_freshness`) are
repo-local direct registrations anchored to `${CLAUDE_PROJECT_DIR}` (`cd
"$CLAUDE_PROJECT_DIR" && ...`), a different anchor for a different consumer
(this repository's own Claude Code session, not a vendored plugin install),
and Decision item 1's
plugin-root invariant does not bind them.

Issue #5151's six-role re-affirmation of the consolidated-dispatcher decision
under matcher-union loss is moot for the Copilot side: there is no Copilot
dispatcher left to re-affirm. The Claude-side dispatcher
(`invoke_dispatch_claude.py`) survives for the session-scoped groups.

Re-adding any tool-use hook requires re-establishing a runtime contract here
from scratch. Do not read the retired amendments above as a contract a new hook
inherits; they describe deleted code. See ADR-097 "Re-evaluation Triggers".


### 2026-10-08 amendment: the real-CLI smoke gates pull requests (issue #6069)

This amendment changes where the authenticated smoke runs. It does not change
the runtime contract above. Owner decisions D20 to D26 are recorded in
`.project-toolkit/critique/ADR-114-debate-log.md` round 5, and ADR-114
Decision 13 holds the gate policy.

- `.github/workflows/nightly-cli-smoke.yml` is deleted. It was replaced by `.github/workflows/plugin-cli-smoke.yml`, which runs on pull requests that change a path in `scripts/validation/cli_smoke_paths.py`. Its result check, `CLI Smoke Result`, blocks merge. Wherever this ADR names the nightly workflow below, read `plugin-cli-smoke.yml`. The tests it runs are the same files, so the coverage named in Decision items 3 and 6 is unchanged.
- There are now three pinned CLIs: Claude Code, Copilot CLI, and Codex CLI.
  The Codex leg installs the Claude plugin and reads no credential.
- Credentials reach only the execution steps, as Decision item 6 requires. The
  Claude leg now reads `CLAUDE_CODE_OAUTH_TOKEN`, not `ANTHROPIC_API_KEY`.
- Decision item 6 and the 2026-07-22 note say Renovate cannot auto-merge the pins. That was already false before this amendment: `renovate.json` sets `automerge: true` for all three CLI packages, and `tests/test_renovate_config.py` pins it. Each bump edits `plugin-cli-smoke.yml`, which is a smoke path, so the smoke runs on it. GitHub auto-merge waits for that result only after the owner adds `CLI Smoke Result` to the branch ruleset (ADR-114 Decision 11 item 8). Until then, a pin bump can merge before its smoke is approved.
- Budget exhaustion is an accepted gap (D26). Each leg must pass a zero-token
  load check. Prompt-based checks that hit an exhausted quota or credit balance
  skip with a marker and do not fail the leg. Auth failures still fail.

### 2026-11-25 amendment: the Claude and Copilot real-CLI legs are deleted

Commit `3f145f26fd` (2026-11-25), on the branch of pull request #7654, deleted the `smoke` job from `.github/workflows/plugin-cli-smoke.yml`, with every other job gated by an `agent-*` environment. If `main` does not hold that commit, a fetch of `refs/pull/7654/head` from `rjmurillo/ai-agents` makes it readable. ADR-057, the `/spec` CI leg amendment of 2026-11-25, holds the reason. The runtime contract above is unchanged. What changed is which of its checks a workflow still runs. The 2026-10-08 amendment stays as dated history; where it and this one differ, this one states the present. Review record: `.project-toolkit/critique/agent-env-adr-amendments-2026-11-25-debate-log-2.md`.

- The deleted job was defined to run `tests/e2e/test_cli_hook_e2e.py` and `tests/e2e/test_plugin_load_smoke.py` against Claude Code and Copilot CLI on Linux, macOS, and Windows, behind the `agent-claude` and `agent-copilot` approvals. It was the only job in the workflow that read `CLAUDE_CODE_OAUTH_TOKEN` or `COPILOT_GITHUB_TOKEN`. No workflow runs the real-CLI cases of `tests/e2e/test_cli_hook_e2e.py` now. CI runs `tests/e2e/test_plugin_load_smoke.py` only in `smoke-codex`, with `-m "smoke and codex"`. The pre-push job `plugin-load-e2e` selects `-m "not copilot"`, so the Claude plugin-load cases run only there, and only when `claude` is on PATH (the job also runs with `codex` alone). The Copilot ones run nowhere.
- Six jobs remain: `changes`, `authorize`, `smoke-codex`, `smoke-claude-hooks`, `smoke-pi`, and `smoke-result`, which reports `CLI Smoke Result`. None reads a secret. `smoke-claude-hooks` runs `tests/e2e/test_claude_hook_discovery_smoke.py`, which checks that Claude Code discovers the plugin's hooks. It executes no hook and makes no model call.
- The 2026-10-08 instruction to read `plugin-cli-smoke.yml` where this ADR names the nightly workflow no longer holds for the Claude and Copilot legs. That covers Decision items 5 and 6, the 2026-07-22 supply-chain note, the Negative consequences about the trusted nightly smoke and the lagging nightly signal, the Delivered follow-ups paragraph, the exit-trigger detection under Reversibility, and the References entry for the nightly workflow. Its sentence that the workflow runs the same test files is no longer true for those legs.
- Decision item 5: no CI job executes a hook through a real CLI. The pre-push job `hook-anchoring-e2e` in `lefthook.yml` runs the Claude cases of `tests/e2e/test_cli_hook_e2e.py` when a pushed file matches the hook e2e globs in `scripts/validation/cli_smoke_paths.py`. It fails the push when `claude` is not on PATH. It selects `-m "not copilot"`, so the Copilot hook cases run nowhere. For a Copilot CLI change, the Reversibility exit trigger keeps only Decision item 4's re-verification as detection. A push from a clone without the local hooks gets no real-CLI hook check. `installed-plugin-hook-guard.yml` still runs on pull requests, but it installs only `src/copilot-cli`, whose `hooks/hooks.json` registers no hook event, so it has no registered hook to execute. **Amendment 2027-01-01 (ADR-135):** the owner directed that end-to-end tests never run in a local hook, so this replaces the text above and the same text in the first bullet. The pre-push jobs `hook-anchoring-e2e` and `plugin-load-e2e` are removed. The `cli-e2e` job in `.github/workflows/pytest.yml` installs the pinned Claude and Codex CLIs and runs both test files with `-m "not copilot"`, and `Run Python Tests` needs it. `CLAUDE_E2E_LOCAL_API=1` points the real Claude CLI at a local API and a local GitHub server (`tests/e2e/claude_api_stub.py`), so the job sends no model request and gets no model credential. Its setup step gets the read-only `GITHUB_TOKEN` of the job. It proves what the CLI loads, runs, and offers. It does not prove what a model answers or that the real GitHub server works; a person proves those by running the same tests with a login. One Copilot case runs in CI: `smoke-copilot` in `plugin-cli-smoke.yml` runs `test_copilot_plugin_loads_expected_skills`. No workflow runs the other Copilot cases. The anchoring validator of Decision item 1 runs in CI only, so where this record says that it runs at pre-push, read CI.
- Decision item 6: its credential scoping has no CI subject, because the workflow reads no secret. The workflow no longer installs Copilot CLI. The pin under `.github/cli-smoke/copilot/` remains, and `scripts/validation/check_copilot_version_pin.py` still reads it. Renovate automerges a Copilot pin bump (`renovate.json`), and no job installs the new version before it merges.
- The D26 budget-exhaustion gap applied to the deleted job's prompt-based checks. `smoke-claude-hooks` runs with no skip marker allowed, so its two tests must pass.

### 2026-11-04 amendment: advisory plugin Stop group (REQ-048 TASK-006)

This is the runtime contract for one advisory `Stop` group, the fresh contract the ADR-097 section above asks a new hook to write. No tool-use contract returns.

- Group `plugin-stop-1-reflect_nudge` (`templates/hooks/dispatch_groups.json`) runs `Stop/invoke_reflect_nudge.py` on `Stop` only. Its shim sets `copilotExclude: true`, so the Copilot tree has no entry for it.
- The command hands `--advisory` to `invoke_dispatch_claude.py`. The flag rides the registration, not the manifest, so the policy holds when the manifest cannot load. The manifest's `advisory: true` must agree with it.
- The hook's output leaves as one `{"systemMessage": ...}` document. A block decision from the hook is suppressed, with one stderr line.
- `--advisory` is reserved to the single group `plugin-stop-1-reflect_nudge` on `Stop`. The launcher refuses it on any other event (exit 2, one stderr line; the prompt-preserving id in Decision item 5's 2026-11-20 carve-out exits 0 instead), and `run_group` refuses it too. On any other Stop group the launcher drops the flag with one stderr line, since exit 2 would block the Stop. When the manifest cannot load the event is unknown, so only that group id fails open and any other id exits 2, apart from the prompt-preserving id added on 2026-11-20. `tests/hooks/test_plugin_stop_registration.py` pins the set: the registrations carrying `--advisory` in `templates/hooks/hooks.json` and `src/claude/hooks/hooks.json` are exactly that group, and all are `Stop`.
- Every launcher failure path of that group exits 0 with one stderr line: manifest load, the self-host check, oversized stdin, an exception, an invalid contract, a missing shim, and a non-zero hook exit. A block decision never leaves an advisory group, in `gate_all` or `gate` mode. The self-host bail applies too: in the publishing checkout the launcher exits 0 and `.claude/settings.json` runs the hook instead.
- Groups without the flag are unchanged, and Decision item 5 still binds them. This group exits 0 on failure because ADR-084 rule 2a condition a (proposed 2026-10-31, accepted 2026-11-04 by the REQ-048 TASK-006 owner decision, which ADR-084 calls D26 and which is unrelated to this ADR's D26) asks for exit 0 on every path, launcher included. Decision item 1 still binds the registration.
- Rollback: remove the group from `dispatch_groups.json` and rebuild, or set `AI_AGENTS_RETRO_NUDGE_THRESHOLD=0` to silence the friction branch. REQ-048 AC-19 (the friction branch precision gate) was amended 2026-11-03 under REQ-048 owner decision D19: cross-validation scored 12 of 16 (75 percent), Wilson lower bound 0.505. `claude_hook_dispatch.py` ships as byte copies in `src/claude/lib/` and `src/copilot-cli/lib/`, pinned by the parity row `lib-claude-dispatch-copies`, not as symlinks. ADR-119 decision 14 links only five `lib` entries and keeps this module a real file, and ADR-119 Alternative D records that some installers do not preserve links (the npm bundler dropped linked skills).
- Tests: `tests/hooks/test_advisory_stop_launcher.py` (each path, with a plain-group control), `tests/hooks/test_plugin_stop_registration.py`, and `tests/hooks/test_plugin_stop_runtime.py`. The real-CLI smoke `tests/e2e/test_cli_stop_nudge_e2e.py` is opt-in, absent from `plugin-cli-smoke.yml`, and run live 2026-11-04 on Claude Code 2.1.318, 3 passed; the first run failed because the plugin hooks file sat at the plugin root, fixed by owner decision D28 (2026-11-04, REQ-048 TASK-006, see ADR-109 section 2 amendment).

## Decision

1. **Anchor every plugin hook command to the plugin root.** Bash uses
   `${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT}}`; PowerShell uses the
   equivalent `if`/`else` subexpression with the same fallback order; Claude
   plugin commands use `${CLAUDE_PLUGIN_ROOT}`. Enforced by
   `scripts/validation/validate_hook_anchoring.py`, which derives the expected
   Copilot shape from the generator rather than hardcoding it. It runs both
   pre-push (`pre_pr.py`) AND server-side in CI
   (`.github/workflows/validate-plugin-manifests.yml`, triggered on any
   `**/hooks/hooks.json` or manifest change), so a `--no-verify` push, a fork PR
   without local hooks, or a merge cannot ship an unanchored path past CI.

   Generated `cwd: "."` is not a plugin-script locator. This decision does not
   depend on its runtime interpretation.

2. **Customer-facing generated artifacts MUST be runtime-verified before
   release.** Codified as the former `generated-artifacts` rule (now at `.claude/skills/ai-agents-generation-and-release/references/rule-generated-artifacts.md`): verify the
   runtime contract by running the target tool (not docs or analogy); ship a
   runtime-contract test that executes the artifact under the real cwd and
   environment, with a negative control; gate the committed artifact; smoke-test
   in the real CLI. Self-referential string-match tests of the generator's own
   output do not satisfy this.

3. **Establish failure mode FM #11** in `.agents/governance/FAILURE-MODES.md`:
   "Customer-facing generated artifact shipped without runtime verification."

4. **Record the verified contract with the measured tool versions.** Future
   changes that depend on the contract cite this ADR and the decision memory,
   and re-verify if the host CLI version changes materially.

5. **Hook launchers MUST fail closed and loud, not silently degrade.** A launcher
   path or resolution failure must surface (a non-zero exit or a visible error),
   never be masked by a wrapper that exits 0 with only a warning. A silent exit 0
   disables the hook without anyone knowing, trading a loud, learnable bug for a
   silently lost protection (the silent-failure anti-pattern). The defense against
   the environment-wedge is prevention: anchoring and the runtime-contract gate
   catch artifact defects; an executed real-CLI smoke catches vendor launcher
   drift. Release evidence must distinguish those two coverage levels.
   Launcher-level fail-open was proposed and rejected on this basis; issue #2230
   is closed addressed-by-prevention. Carve-out: the advisory `Stop` group
   `plugin-stop-1-reflect_nudge` (2026-11-04 amendment) fails open, since a
   failed nudge must never block a Stop; `--advisory` is refused elsewhere. Second carve-out (2026-11-20, issue #7493): the `UserPromptSubmit` group `plugin-userpromptsubmit-1-memory_recall`, reserved by id in `_PROMPT_PRESERVING_GROUP_IDS`, reports launcher failures on stderr and exits 0. It also drops a shim's blocking decision document, since exit 2 on that event erases the user's prompt and the group enforces no policy; ADR-109's 2026-11-20 amendment, item 6, records the contract, and `tests/hooks/test_dispatch_prompt_preserving.py` pins it.

6. **Authenticated smoke MUST install reviewed top-level CLI versions before
   receiving credentials.** `.github/workflows/nightly-cli-smoke.yml` installs
   exact npm versions with no smoke credentials in job or install-step scope.
   Only the real-CLI execution steps receive `ANTHROPIC_API_KEY` and
   `COPILOT_GITHUB_TOKEN`. Renovate tracks both pins but cannot auto-merge their
   updates. Every Copilot smoke command also passes `--no-auto-update`; the npm
   pin alone does not hold the runtime binary version. Each accepted bump is a
   material host-version change under Decision item 4.

## Consequences

### Positive

- A non-resolving hook is covered by three distinct layers. Two run in CI with
  no auth. The third supplies vendor-runtime evidence only when it executes:
  - `scripts/validation/validate_hook_anchoring.py`: validates the committed
    artifact against the generator's shape. Runs pre-push and in CI
    (`validate-plugin-manifests.yml`). No auth.
  - `tests/build_scripts/test_generate_hooks_runtime_contract.py`: executes the
    generated command via the shell under a non-plugin cwd with a negative
    control. Runs in pytest CI. No auth. Verifies path resolution, NOT the real
    CLI launcher semantics.
  - `tests/e2e/test_cli_hook_e2e.py`: committed harness for installing the
    plugin into real Copilot and Claude CLIs and running a hook. It needs
    auth/credits. Pre-push selects it on hook-path changes, and it skips loudly
    when prerequisites are absent. This ADR does not claim the harness was run
    for the 1.0.72-1 amendment.
- The runtime contract is documented, so the next maintainer does not re-derive
  it or assume it from analogy.
- The verification requirement generalizes to other customer-facing generated
  artifacts (MCP config, agent/skill files).

### Negative / Costs

- The real-CLI e2e needs the CLIs plus authentication and model credits, which
  bare CI lacks. Pre-push selects it, but absent prerequisites cause a loud
  skip rather than evidence of execution. The trusted nightly workflow runs
  authenticated cross-platform smoke and fails when the smoke skips, but a
  branch run still needs explicit evidence before claiming vendor-runtime
  verification.
- When invoked with prerequisites, the selected pre-push e2e adds latency and
  credit cost on hook-path changes.
- A vendor release is not exercised until its pinned update is reviewed and
  merged. This delay prevents a newly published npm package from receiving
  repository credentials before review.
- Top-level pins do not lock transitive npm dependencies. A compromised
  transitive install could alter the CLI that later receives credentials. The
  current control removes credentials from package installation and makes
  top-level release changes reviewable; it is not an egress containment boundary.
- The nightly is a lagging, pin-specific signal. It does not test a vendor
  release before the pin update merges. Anchoring, static and simulated runtime
  gates, and loud launcher failure remain the user protection during that gap.

### Residual risk (mitigated by prevention and loud failure)

Anchoring fixes the known path bug; a *different* future launcher failure (a
renamed/dropped vendor env var, a script deleted by a partial update, an
interpreter off PATH) could still occur. The defense is not a launcher fail-open
(which would silently disable the hook); it is prevention plus detection: the
runtime-contract gate (Decision item 2) catches the simulated contract, and an
executed real-CLI smoke can catch launcher-specific drift. Any launcher failure
that still escapes fails loud so it is detected and fixed rather than masked.
Launcher-level fail-open was considered and rejected (issue #2230, closed
addressed-by-prevention).

### Delivered follow-ups

Issue #2231 is closed. The Windows PowerShell simulation runs in
`.github/workflows/pytest.yml`; `validate_hook_anchoring.py` discovers platform
hook artifacts from template configuration; and
`.github/workflows/nightly-cli-smoke.yml` runs authenticated smoke from trusted
contexts and fails if the smoke does not execute. It installs exact reviewed
top-level CLI versions, scopes credentials to execution steps, and relies on
non-automerge Renovate updates to surface new releases. This is version-specific
evidence after a pin update merges, not an immediate latest-release tripwire.

(Launcher-level fail-open was considered and rejected; issue #2230 is closed
addressed-by-prevention. The defense is prevention plus loud failure, per Decision
item 5.)

## Alternatives Considered

- **Keep structural tests only.** Rejected: structural validation passed for 33
  days while the artifact wedged customers.
- **Document the contract without a gate.** Rejected: trust-based requirements
  degrade (see `PROTOCOL-ANTIPATTERNS.md`); the gate produces an artifact CI can
  inspect.
- **Hand-merge generated `hooks.json` on conflict.** Rejected: generated
  artifacts are regenerated from merged source; hand-merging reintroduces drift.

## Reversibility and Vendor Lock-in

- **Lock-in level: Medium.** The anchoring depends on vendor-owned host
  contracts: Copilot CLI's documented plugin-root variables and cwd semantics,
  plus Claude Code's `CLAUDE_PLUGIN_ROOT`. There is no host-neutral standard.
- **Exit trigger:** a host CLI version that changes the cwd semantics or renames
  or drops the plugin-root variables. Detection: Decision item 4's
  re-verification on a material version bump and the real-CLI e2e when it runs
  (nightly cross-platform workflow).
- **Mitigation:** the runtime-contract test and the recorded decision memory make
  an artifact defect observable; a launcher failure fails loud. Vendor-runtime
  drift is caught by an executed real-CLI smoke or surfaced at runtime instead
  of being silently swallowed.
  The decision is reversible: if the vendor publishes a stable mechanism, swap the
  anchor token in
  `build/scripts/generate_hooks_emit.py::_build_copilot_entry` and regenerate.

## References

- `.project-toolkit/retrospective/2026-06-02-pr-2205-customer-wedge-incident.md`. The incident.
- The former `generated-artifacts` rule (now at `.claude/skills/ai-agents-generation-and-release/references/rule-generated-artifacts.md`). The binding rule.
- `.claude/rules/canonical-source-mirror.md`. Self-referential test anti-pattern.
- `.agents/governance/FAILURE-MODES.md`. FM #11.
- `scripts/validation/validate_hook_anchoring.py`. The committed-artifact gate.
- `tests/build_scripts/test_generate_hooks_runtime_contract.py`. Runtime-contract test.
- `tests/e2e/test_cli_hook_e2e.py`. Prerequisite-dependent real-CLI smoke
  selected by pre-push.
- Serena memory `decision-copilot-cli-hook-plugin-root-contract`. Verified contract.
- `.github/workflows/validate-plugin-manifests.yml`. Server-side anchoring gate.
- `.github/workflows/nightly-cli-smoke.yml`. Authenticated, version-pinned
  cross-platform vendor-runtime smoke.
- `tests/test_nightly_cli_smoke_security.py`. CLI pin and credential-scope
  regression contract.
- `tests/e2e/copilot_hook_probe.py`. Shared no-auto-update Copilot command
  contract.
- `renovate.json`. Non-automerge update path for the two CLI pins.
- `.project-toolkit/critique/ADR-071-debate-log.md`. Six-agent review debate.
- `.claude/skills/agent-harness-reference/references/probe-evidence.md`.
  Curated probe summary for the 1.0.72-1 amendment.
- [Pinned Copilot CLI changelog](https://raw.githubusercontent.com/github/copilot-cli/fd24cea5cb11da4e630485ff2d9269318b8c2a4e/changelog.md).
  Official DOCS-SAY version transitions and plugin-root variables.
- [GitHub Copilot hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference).
  Official DOCS-SAY event and behavior contract.
- Issues #2205 (fix), #2223 (module-size/complexity debt), #2230 (launcher
  fail-open, closed: rejected, addressed-by-prevention), #2231 (closed:
  Windows contract simulation, artifact discovery, authenticated smoke),
  #4874 (require-subagent-model gate), #4917 (`serena_worktree_scope`
  anchoring fix), #5013 (Copilot-only `push_pr_script_identity_guard`
  exclusion; policy owned by ADR-085 Decision 7), #5061
  (`serena_memory_scope_guard`), #5154 (`push_pr_script_identity_guard`
  deleted from both harnesses; policy owned by ADR-085 section 8).
- ADR-085. Cross-harness permission-surface asymmetry; owns the security
  judgment behind the 2026-08-14 and 2026-08-18 amendments above.
- `.project-toolkit/architecture/ADR-084-vendored-hook-roi-bar.md ("What this ADR does NOT do")`. The
  security-control carve-out that ADR-085 section 8 complies with by not
  invoking the ROI bar. ADR-084 is not the driver for the 2026-08-18 deletion.
- `.project-toolkit/critique/ADR-068-071-085-5013-debate-log.md`. Issue #5013
  containment and exclusion review.
