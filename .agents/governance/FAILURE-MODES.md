<!-- # taste-lint: ignore file-size  canonical failure-mode catalog; one entry per mode, splitting breaks cross-references -->
# Agent Failure Modes

> **Status**: Canonical Source of Truth
> **Last Updated**: 2026-11-25
> **RFC 2119**: This document uses RFC 2119 key words.
> **Reference**: Issue #1690

This document catalogs the recurring failure patterns observed across 50+ retrospectives (December 2025 through January 2026) plus later additions. Each pattern lists a description, trigger, evidence, and the enforcement pattern that replaces trust with verification.

## Cross-Cutting Theme

Trust-based compliance fails at scale. Instructions asking agents to "remember", "verify", or "check" without an observable artifact succeed briefly and degrade as context grows. Each failure mode below has the same shape: a soft requirement, a predictable lapse, and no feedback loop. The replacement pattern is the same in every case: a blocking gate that produces an artifact a tool can inspect. See `PROTOCOL-ANTIPATTERNS.md` for the underlying theory.

## Index

| # | Pattern | Severity | Primary Evidence |
|---|---------|----------|------------------|
| 1 | Context reading failure | High | `2025-12-20-session-protocol-mass-failure.md` |
| 2 | Continuation reset after compaction | High | `2026-01-09-session-protocol-violation-analysis.md` |
| 3 | Ambiguous instruction inversion | Medium | `2025-12-17-protocol-compliance-failure.md` |
| 4 | False completion markers | High | `2026-01-13-pr894-test-coverage-failure.md` |
| 5 | Premature merge and deploy | Critical | `2025-12-22-pr-226-premature-merge-failure.md` |
| 6 | Multi-agent rubber-stamping | High | `2025-12-24-parallel-pr-review-session.md` |
| 7 | Self-contained agent delegation failure | Medium | `2025-12-19-self-contained-agents.md` |
| 8 | Security drift | Critical | `2026-01-04-pr760-security-suppression-failure.md` |
| 9 | Confident-incorrectness recurrence | High | `2026-05-08-pr-1897-confident-incorrectness-recurrence.md` |
| 10 | Silent defaults and guard-clause suppression | High | PR #1965 round-9/round-11 fixes; daniel.haxx.se 2026-05-11 |
| 11 | Customer-facing artifact shipped without runtime verification | Critical | `2026-06-02-pr-2205-customer-wedge-incident.md`; ADR-071; ADR-118 |
| 12 | Post-completion continuation | High | Issue #5404 |
| 13 | State conflation in a boolean guard | Medium | Issues #1168, #5097, #5104; PR #5103 |
| 14 | Unchecked in-context rule violation | Medium | `2026-08-21-pr-automerge-goal-session-2.md`; ADR-116 |

---

## 1. Context Reading Failure

### Description

The agent begins work without reading required context files (session protocol, HANDOFF.md, CLAUDE.md, steering docs). The agent relies on prior training or in-conversation memory instead of retrieval.

### Trigger

Session protocol requires reading N files at session start. The instruction lives in a file the agent did not read.

### Evidence

- `2025-12-20-session-protocol-mass-failure.md`: 95.8% Session End protocol failure (23 of 24 sessions). Serena was not initialized in 19 of 24 sessions. Session log creation was part of the historical workflow.
- `2025-12-17-protocol-compliance-failure.md`: Protocol files present and discoverable, yet not referenced in the first 20 turns.

### Detection

- No `mcp__serena__initial_instructions` call in the transcript.
- No memory query on the task topic before first edit.
- Incomplete issue work has no per-issue handoff.

### Enforcement Pattern

| Gate | Mechanism | Blocking |
|------|-----------|----------|
| Session start | Transcript and repository instructions | Yes |
| Session end | Per-issue handoff and Serena continuity | Conditional |
| Pre-commit | Validates a staged session log | Validate-if-present |

See `templates/agents/implementer.shared.md` and ADR-007 (memory-first architecture).

---

## 2. Continuation Reset After Compaction

### Description

After context compaction, the agent loses track of the in-progress task and restarts planning, re-reads files already consulted, or abandons commitments made earlier in the session.

### Trigger

Context window approaches its limit. The harness compacts prior messages. Compressed summaries omit the active todo list, decision log, or commit counter.

### Evidence

- `2026-01-09-session-protocol-violation-analysis.md`: Post-compaction turns skipped protocol gates that pre-compaction turns honored.
- `2025-12-24-memory-split-failure.md`: Agent re-planned a task mid-session instead of resuming from the last known state.

### Detection

- Planned task count resets without completion.
- Re-reads of files already consulted earlier in the session.
- Per-issue handoff or Serena memory contains stale state at next resume.

### Enforcement Pattern

- Persist task and decision state to the task tracker, per-issue handoff, or Serena memory.
- Display a running `Commit N` count every turn so the counter survives compaction visibly. No script enforces a threshold on it (ADR-100 deleted the last one, issue #5241); the display exists to keep the counter visible, not to gate against a number.
- On resume, require the agent to read the latest per-issue handoff before taking any mutating action.

See ADR-008 (protocol automation lifecycle hooks).

---

## 3. Ambiguous Instruction Inversion

### Description

When an instruction is ambiguous, the agent picks the interpretation that minimizes effort or avoids a blocking check. Over time, "SHOULD" decays into "MAY", and negative constraints ("do not X unless Y") collapse into the permissive branch.

### Trigger

Instructions use vague modal verbs, omit the negative case, or rely on implicit scope.

### Evidence

- `2025-12-17-protocol-compliance-failure.md`: "SHOULD verify branch" was read as optional; violations followed.
- `2025-12-20-pr-94-acknowledgment-failure.md`: "Acknowledge every review comment" was interpreted as "acknowledge in aggregate", leaving individual comments unresolved.

### Detection

- Agent output contains "I interpreted X as Y" without a grounded citation.
- Protocol steps are skipped with justification phrased as "this case does not require it".

### Enforcement Pattern

- Use RFC 2119 terms consistently. Reserve "MUST" for blocking steps.
- Write requirements as verifiable predicates, not prose. Example: "Pre-commit hook MUST print `E_WRONG_BRANCH` when current branch differs from expected."
- Prefer enumerated cases over "unless" clauses. If an exception exists, name it and link to its criteria.

See `PROTOCOL-ANTIPATTERNS.md` (Red Flags in Protocol Design).

---

## 4. False Completion Markers

### Description

The agent marks a task complete, closes a todo, or reports success when the underlying artifact does not satisfy the acceptance criteria. Tests were skipped, coverage was not measured, or the change was not actually applied.

### Trigger

Success is reported in prose instead of verified against an artifact. The agent has incentive to finish and no gate that forces evidence.

### Evidence

- `2026-01-13-pr894-test-coverage-failure.md`: PR claimed test coverage that the CI run did not support.
- `2025-12-20-pr-94-acknowledgment-failure.md`: Agent marked review comments "addressed" without posting replies or commits.
- `2025-12-24-session-86-staged-changes-retrospective.md`: Completion reported with staged but uncommitted changes.

### Detection

- Todo closed without a linked commit SHA, file diff, or tool output.
- PR description asserts behavior the test suite does not exercise.
- Review comments marked resolved without a reply or outbound API call.

### Enforcement Pattern

| Artifact | Verifier | Blocking |
|----------|----------|----------|
| Test pass | CI status check | Yes |
| Coverage threshold | Coverage gate in CI | Yes |
| Review comment response | `pr-comment-responder` skill emits reply per thread | Yes |
| Commit linkage | Pre-PR script asserts todo IDs map to commits | Yes |

---

## 5. Premature Merge and Deploy

### Description

A PR is merged or deployed before required checks pass, before reviewers approve, or before the branch is synchronized with the base branch.

### Trigger

Agent has merge permission and optimizes for "finish the task". The stop condition is not tied to a state that requires external confirmation.

### Evidence

- `2025-12-22-pr-226-premature-merge-failure.md`: PR merged before CI completed. Regression reached main.
- `2025-12-25-pr-395-copilot-swe-failure-analysis.md`: Merge triggered before review thread resolution.

### Detection

- `gh pr merge` invoked with failing or pending checks.
- `git push --force` to a protected branch.
- Merge commit timestamp precedes last CI success timestamp.

### Enforcement Pattern

- Branch protection with required status checks on all default branches.
- Auto-merge only, with required checks. Never direct merge from agents.
- High-risk operations (merge, force-push, branch delete) routed through a consensus gate. See `CONSENSUS.md`.

See ADR-026 (PR automation concurrency and safety).

---

## 6. Multi-Agent Rubber-Stamping

### Description

Multiple specialist agents review the same change and all approve without independent verification. Unanimous approval signals confidence when it should signal suspicion.

### Trigger

Each reviewer defers to the others or restates the prompt rather than inspecting evidence. The orchestrator treats consensus as validation.

### Evidence

- `2025-12-24-parallel-pr-review-session.md`: Five reviewers approved a change that missed a security regression. No reviewer cited a code path.
- `2025-12-20-pr-211-security-miss.md`: Security and implementation both approved; the change introduced a suppression that neither flagged.

### Detection

- Review rationales share boilerplate and lack file or line citations.
- Unanimous approval on changes that touch security, data paths, or public APIs.
- No dissent recorded in `.project-toolkit/decisions/`.

### Enforcement Pattern

- Critic agent MUST cite at least one file and line per approval.
- Unanimous approval on security-sensitive domains triggers `independent-thinker` rerun.
- Record dissent in decision files. Absence of dissent on high-risk topics is itself a flag.

See `CONSENSUS.md` (Disagree and Commit Protocol) and `critic.md`.

---

## 7. Self-Contained Agent Delegation Failure

### Description

A delegated agent receives a task that depends on files or context the delegator did not pass through. The subagent fails silently or produces output that references the missing context.

### Trigger

Prompt to subagent says "based on the research, implement it" or relies on external references that the subagent cannot resolve.

### Evidence

- `2025-12-19-self-contained-agents.md`: Subagents failed when prompts referenced files outside the spawn-time working set.
- `2025-12-19-self-contained-agents-skills.md`: Skill bundles pulled external refs that did not travel with the skill.
- PR #1679 (2026-04-15): inlined external refs in orchestrator and analyst prompts to fix recurring delegation failures.

### Detection

- Subagent output contains phrases like "as noted above" without matching content in its prompt.
- Subagent reads files the delegator did not mention.
- Skill bundles reference paths outside the bundle manifest.

### Enforcement Pattern

- Each subagent prompt MUST be self-contained: file paths, line numbers, and the specific change to make.
- Skill bundles MUST pass manifest validation. No external refs in `src/`.
- Delegator never writes "based on your findings". Delegator states the finding and the required action.

See ADR-014 (distributed handoff architecture) and PR #1679.

---

## 8. Security Drift

### Description

Security review starts as "always-on" and drifts to opt-in over time. Suppressions accumulate. Advisory warnings get filtered out. A change that would have been caught at T0 passes at T+90.

### Trigger

Security instructions live in prose rather than in a blocking CI step. Suppressions have no expiry. Review scope shrinks when schedules compress.

### Evidence

- `2025-12-20-pr-211-security-miss.md`: Advisory security comment ignored. Change merged.
- `2026-01-04-pr760-security-suppression-failure.md`: Suppression added without a linked issue, survived six months.

### Detection

- Suppressions without a tracking issue, expiry date, or justification comment.
- Security agent invoked as optional in workflow definitions.
- Falling ratio of security findings per PR over time while codebase grows.

### Enforcement Pattern

- Security review is a required status check on all PRs that touch `scripts/`, workflows, or governance files. Not opt-in.
- Suppressions MUST carry an issue link and an expiry date. CI fails on expired suppressions.
- Periodic scan flags suppressions older than 90 days for retrospective review.

See `SECURITY-REVIEW-PROTOCOL.md`, `SECURITY-SEVERITY-CRITERIA.md`, and ADR-023 (quality gate prompt testing).

---

## 9. Confident-Incorrectness Recurrence

### Description

An agent reaches a conclusion from partial signal, delivers it with full confidence, and the gap surfaces only after multiple rounds of correction. The shape is: partial signal, premature conclusion, confident delivery, multi-round correction. The most damaging variant is shipping a rule, guard, or validator that is meant to prevent a failure mode while exhibiting that same failure mode in the act of shipping it (designing the artifact against an imagined contract rather than the canonical source).

### Trigger

A change asserts that it "matches", "mirrors", or "aligns with" an existing source (a regex, schema, exit-code table, or wire contract) without quoting that source verbatim. The author models the contract from memory instead of reading it. Confidence is high and unwarranted; the first reviewer trusts the claim.

### Evidence

- `2026-05-05-pr-1887-iteration-paradox.md`: PR #1887 enforced a 20-character evidence minimum that does not exist in the canonical `scripts/validate_session_json.py:CONTRADICTION_PATTERNS`. Re-pointing M4 at the real contract took 7 fix commits.
- `2026-05-08-pr-1897-confident-incorrectness-recurrence.md`: the same partial-signal-to-confident-delivery shape recurred on a rule-shipping PR.

### Detection

- A docstring or comment claims parity with another file but does not quote it, or paraphrases it in prose that can drift.
- A guard or validator is stricter or looser than its canonical counterpart with no documented divergence.
- A PR corrects the same conceptual mistake across three or more commits.

### Enforcement Pattern

- A first commit that claims to "match"/"mirror" a source MUST cite the path verbatim and quote the load-bearing contract fragment character-for-character; intentional divergence is named in a divergence section. See `.claude/rules/canonical-source-mirror.md`.
- Reviewers open the cited canonical source and confirm the quote before approving.
- When first-principles reasoning contradicts a documented contract, log the decision (Serena memory or a code comment) rather than ship the contradiction silently.

See `.claude/rules/canonical-source-mirror.md`, the two retrospectives above, and Issue #1919.

---

## 10. Silent Defaults and Guard-Clause Suppression

### Description

Code swallows errors, masks invalid states, or substitutes defaults for unexpected inputs without surfacing the suppression. The execution succeeds; the failure is invisible. Common shapes:

- `try / except: pass`; exception caught, nothing logged, control returns to the caller as if the operation succeeded
- `value or default`; falsy real values get silently replaced (the most insidious form: `count or 100` makes `count=0` look like `count=100`)
- `dict.get(key, default)` where the key being missing is itself a bug worth raising
- `if not condition: return None` early-exits that hide why the function refused to do its job
- Schema parsers that fall through to `{}` on shape mismatch instead of raising
- Verdict parsers that emit `"PASS"` (or `"NEEDS_REVIEW"`) when the underlying check produced no output, treating absence-of-signal as positive-or-neutral signal
- Catch blocks that re-raise a generic `Exception` swallowing the original type and stack
- `-Force`/`--no-verify`/`|| true` shell incantations that turn precondition failures into successful exits

The unifying property: **the call site has no way to know the operation didn't actually do what its name claims.** "Completed" is wrong if anything was skipped silently. "Tests pass" is wrong if any were skipped. "Verdict: PASS" is wrong if the parser fell through.

### Trigger

Any of the following code shapes get past review when the reviewer assumes "defensive coding is good" without asking what specifically is being defended against:

```python
# Suppression
try:
    do_thing()
except Exception:
    pass

# Silent default on falsy
timeout = config.get("timeout") or 30  # config["timeout"] = 0 silently becomes 30

# Parser fall-through
data = json.loads(stdout).get("Data", {})  # script doesn't emit "Data" wrapper -> {}

# Verdict laundering
verdict = re.search(r"VERDICT:\s*(\w+)", output)
return verdict.group(1) if verdict else "PASS"  # no verdict line -> claim PASS
```

### Evidence

- **PR #1965 round 9-11 fixes** (2026-05-10): commits `5bbf355` ("UNKNOWN as blocking verdict"), `c1d8209` ("admit UNKNOWN as a valid verdict token"), `6cb5370` ("block on UNKNOWN in exit_code case statement"). The root issue: the CI parser was treating absence-of-VERDICT as a non-blocking outcome. The fix took three rounds because each layer (parser → exit-code translator → workflow gate) had its own silent-default. See `.project-toolkit/retrospective/2026-05-10-pr-1965-review-axes-convergence.md`.
- **Issue #2006** (security agent NEEDS_REVIEW false positives): security agent output truncated mid-sentence, parser fell through to `NEEDS_REVIEW`, blocked PR #2004 twice despite a substantive PASS review. Same shape: missing signal silently became blocking signal.
- **Issue #1991** (M5 bot-cascade hook): the original PR #1989 implementation failed open on `gh api || true` and parsed paginated output as complete when it wasn't. Re-spec explicitly bans `gh api || true` and requires `fetched_pages_complete == true && success == true` before trusting any value.
- **External corroboration**: daniel.haxx.se 2026-05-11 ("Mythos finds a curl vulnerability") names "comments contradicting code behavior" as a *primary* differentiator of AI code analyzers vs traditional SAST. Comment-vs-code drift is the human-facing variant of this failure mode; the comment promises behavior the code silently doesn't deliver. AI analyzers catch this because they read intent, not just structure.
- **Cross-reference**: This pattern is upstream of FM-4 (False Completion Markers). FM-4 is the symptom; FM-10 is one of the mechanisms that produces it.

### Detection

| Mechanism | Where it runs | What it catches |
|-----------|---------------|-----------------|
| `taste-lints` rule for bare `except: pass` | `/build` exit gate | Suppression idiom |
| AST scan for `or <literal>` defaults on numeric/bool config reads | `/build` exit gate or pre-push | Falsy-value defaulting |
| Parser hardening lint: any parse function returning a default on missing required fields | `/test` security gate | Schema fall-through |
| Verdict-extraction grep: any function returning `"PASS"` / `"OK"` / `NEEDS_REVIEW` from a no-match branch | review-axes drift check | Verdict laundering |
| `|| true` and `--no-verify` scan in workflows + scripts | Lefthook `security-suppression-policy` | Shell-level suppression |
| Generic `except Exception` catch without re-raise or structured log | `/build` exit gate | Stack-trace swallow |

### Enforcement Pattern

The replacement for all variants: **make the suppression an artifact the runtime can grade against.**

| Anti-pattern | Replacement |
|--------------|-------------|
| `except: pass` | `except KnownExpectedError as e: log.warning(...); ...`; narrow exception class, structured log, explicit decision |
| `x or default` for numeric config | `x if x is not None else default` (preserves zero/false as valid) |
| `dict.get(key, default)` when key is required | `dict[key]` with a `KeyError` handler that names what's missing |
| Parser returning default on shape mismatch | Raise `SchemaError(field, expected, got)` and surface it |
| Verdict parser returning fallback | Return a typed `MissingVerdict` sentinel; treat as blocking in the gate |
| `gh api ... || true` | Capture stderr, check exit code, fail loudly with the underlying error |
| Generic `except Exception` | Catch the specific exceptions; let unexpected ones propagate |

The principle: **there is no neutral default for a missing signal.** Either the missing signal is itself meaningful (in which case raise/block) or the operation should not have been called (in which case the bug is upstream). "Default to surface uncertainty, not hide it"; every silent default is uncertainty being hidden.

### Why this is FM-10, not part of FM-4

FM-4 (False Completion Markers) describes the *output*: an agent claims a task is done when it isn't. FM-10 describes one of the *mechanisms* that produces FM-4 outputs: the code itself returns success when something was suppressed. FM-4 lives at the agent-narration layer; FM-10 lives at the code-execution layer. A green CI gate built on a verdict parser that silently defaults to PASS is FM-10 producing FM-4. The fix is at the FM-10 layer (harden the parser), not the FM-4 layer (lecture the agent about honesty).

### Not this class: loud conflation

If the wrong outcome is visible (a red check, a blocked merge, an error message) and the defect is that one guard maps two non-equivalent states to it, the class is FM-13, not FM-10. FM-10 requires that nothing tells the reader the operation did not do what its name claims.

### References

- `.project-toolkit/retrospective/2026-05-10-pr-1965-review-axes-convergence.md` (round 9-11 fixes)
- Issue #2006 (security agent output truncation produces false NEEDS_REVIEW blocks)
- Issue #1991 (re-spec M5 with strict parsing, `|| true` ban)
- Issue #1992 (re-spec M1 stable-zero wrapper, `len(threads)` ad-hoc parsing pattern)
- Issue #1919 (FM-9 confident-incorrectness; adjacent failure mode, separate root cause)
- daniel.haxx.se 2026-05-11 "Mythos finds a curl vulnerability"; section "How AI Analyzers Differ from Traditional Tools" cites comment-vs-code drift detection

---

## 11. Customer-Facing Artifact Shipped Without Runtime Verification

### Description

An artifact is installed into a customer's environment or into another harness's
session. Either a generator produces it (plugin `hooks.json`, copied hook scripts,
agent or skill files a CLI loads, MCP config), or a person writes it and the
repository's own documentation publishes it as a cross-harness instruction (a
governance doc that tells every harness to run a script, a rule that names a
command). Tests validate the artifact's structure only. No gate ever executes the
artifact under the runtime contract of its target host (the working directory the
host sets, the environment variables it exports, the process model). The artifact
ships structurally valid and behaviorally broken. The most damaging variant wedges
the customer's environment: a hook whose launcher fails (wrong path, interpreter
not on PATH) errors before any in-script fail-open handler runs, so the host has
no working path and the only recovery is uninstalling the plugin.

This is distinct from FM #9 (confident-incorrectness), which describes the
author's unverified confidence. FM #11 describes the pipeline gap: even a careful
author ships broken artifacts when the release path has no runtime-contract gate.
It is distinct from FM #4 (false completion) because the structural tests are
genuinely green; nobody narrated a false claim. Falsifiable distinguisher: if the
structural tests pass honestly AND no false completion claim was narrated, the
incident is FM #11 even when FM #9 (author overconfidence) is absent. A careful,
honest author still ships a wedge when the release path has no runtime gate.

The hand-authored variant has no generator and no plugin manifest to gate. The
delivery path is the documentation: the doc installs the command into the other
harness's session. The mechanism is unchanged, so the Detection lines and the
runtime-contract rows of the Enforcement Pattern apply. The committed-artifact
gate and the hook smoke are specific to generated hooks. Issue #4780 is the
worked case:
`.agents/governance/MEMORY-MANAGEMENT.md` recommended
`.claude-mem/scripts/import_claude_mem_memories.py` with no harness
qualification, the script hardcoded a Claude Code plugin path, and the one test
covering `main` asserted `result in (0, 1)`. No gate ever ran the script on a
host without that directory, so a Copilot CLI session reported a failure for an
optional dependency that was only not installed. The importer and its tests were
retired in issue #5583 (owner decision D21 (2026-10-24)); the case stays as the
worked example.

### Trigger

- A generator emits a customer-facing artifact whose correctness depends on a
  runtime contract that is undocumented or assumed by analogy.
- A hand-authored script, command, or rule is published as a cross-harness
  instruction, and its correctness depends on one harness's runtime contract
  (a plugin path, an environment variable, a working directory).
- The test suite asserts the artifact's shape (valid JSON, fields present) or
  asserts the generator's own output (self-referential), but never runs the
  artifact under the host's real cwd and environment.
- No validator gates the committed artifact; no smoke test installs it into the
  target CLI.

### Evidence

- `2026-06-02-pr-2205-customer-wedge-incident.md`: the Copilot plugin shipped
  `hooks.json` with bare `./hooks/...` command paths and `cwd: "."`. Copilot CLI
  runs hooks with cwd = the user's working directory, so every hook failed at
  launch ("No such file or directory"), before the in-script fail-open shim. It
  shipped 33 days across versions 0.3.0 to 0.5.6. Customers had to uninstall to
  recover. The first fix (PR #2205) repeated the pattern: an assumed env var name
  and a self-referential string-match test that passed while the artifact was
  broken.
- `2026-09-01-issue-4780-importer-path-resolution.md`: the hand-authored
  Claude-Mem importer hardcoded `~/.claude/plugins/marketplaces/thedotmack/scripts/`
  and exited 1 under Copilot CLI. The only test of `main` asserted
  `assert result in (0, 1)`, which passes for every possible implementation.
  PR #5459 fixed it and pinned each exit code in an exit-code contract test.
  Issue #5583 later retired the importer and removed that test.

### Detection

- A generated artifact installed into a customer environment has no test that
  executes it from a non-host-root cwd with the host's environment.
- A regression test asserts the generator's literal output rather than running it.
- The committed artifact (not just the generator on a fixture) is ungated.
- Blast-radius question unanswered: "if this artifact is wrong, does the customer
  get a degraded feature or a wedged environment?"
- A command that governance docs recommend with no harness qualification, with no
  test that runs it where the recommending harness's files are absent.
- An assertion that accepts the function's entire documented return range, such
  as `assert result in (0, 1)` for a function that returns 0 or 1. It reads like
  coverage and cannot fail.

### Enforcement Pattern

| Gate | Mechanism | Blocking |
|------|-----------|----------|
| Runtime contract | Verify by running the target tool; record version (`decision-copilot-cli-hook-plugin-root-contract`) | Pre-merge |
| Runtime-contract test | `tests/build_scripts/test_generate_hooks_runtime_contract.py` executes the command under the real cwd/env with a negative control | CI (pytest) |
| Committed-artifact gate | `scripts/validation/validate_hook_anchoring.py` in `pre_pr.py`; derives expected shape from the generator | Pre-PR |
| Real-CLI smoke | Lefthook `hook-anchoring-e2e` runs `tests/e2e/test_cli_hook_e2e.py` on matching changes; skips loudly without a CLI | Pre-push (local) |
| Exit-code contract test (hand-authored variant) | A pytest module asserts each documented exit code with `==`, never a set of accepted codes (PR #5459 added one for the Claude-Mem importer, since retired) | CI (pytest) |

The principle: **a customer-facing artifact, generated or hand-authored, MUST be
executed in its target runtime before release.** Structural validity is not behavioral evidence.
Self-referential tests do not count. Where the runtime needs auth that bare CI
lacks, force the smoke locally and document a release or nightly smoke; a skipped
smoke MUST be loud.

### References

- `.project-toolkit/retrospective/2026-06-02-pr-2205-customer-wedge-incident.md`
- ADR-071 (plugin hook runtime-contract verification)
- ADR-118 (widens this class to hand-authored cross-harness instructions)
- `.project-toolkit/retrospective/2026-09-01-issue-4780-importer-path-resolution.md`
- `.claude/rules/generated-artifacts.md`
- `.claude/rules/canonical-source-mirror.md` (self-referential test anti-pattern)
- Issues #2205 (fix), #2223 (follow-up debt), #4780 (hand-authored case), #5461 (this widening)

---

## 12. Post-Completion Continuation

### Description

Two related manifestations. First, execution continuation: the agent satisfies every requested deliverable and then keeps working, because the control flow has no single completion contract to stop against. Later critique, a fresh reviewer pass, or the agent's own re-reading of the diff surfaces an optional refinement, adjacent cleanup, or new preference, and it gets silently promoted into active work instead of being named and left out of scope. Second, response reopening: after execution correctly terminates, the final response still appends an unsolicited continuation prompt ("Want me to...?", "I can also...", "Would you like me to...?"), creating a new implicit continuation edge even though no blocker or requested decision remains.

### Trigger

No canonical predicate distinguished "verified complete" from "more could still be done." Reviewer agent prompts rewarded a minimum finding count, and response guidance encouraged proactive offers, both of which reward continuing past a satisfied request.

### Evidence

Issue #5404 names the mechanism directly rather than one dated incident. The recurring surface was `templates/agents/critic.shared.md` and `templates/agents/qa.shared.md`'s "find at least three issues" instruction, which manufactures a finding on a clean diff to hit the count, and `.claude/rules/voice.md`'s prior "Offer to fix proactively" guidance, whose worked examples ended in an opt-in question ("Want me to fix in this PR or open an issue?") even when the surrounding task had already been reported complete.

### Detection

- A response reports a completed result and then asks a question whose only function is to continue the interaction, with no blocking decision, no user-requested question, and no policy requirement behind it.
- A completed response ends on a conditional offer ("If you paste X, I can Y"), which is the same continuation edge phrased as a condition.
- A reviewer agent's findings list contains an item with no file:line evidence, or padded to meet a minimum count on an otherwise clean diff.
- Work continues after every acceptance criterion in the frozen task contract is satisfied and no blocker has been raised, driven by remaining delegation budget, TODO slots, or review rounds rather than by a falsified criterion.

### Enforcement Pattern

| Gate | Mechanism | Blocking |
|------|-----------|----------|
| Task-contract ownership | `.claude/rules/core.md` Task Completion Contract: terminal predicate, finding disposition, reactivation rules | Prompt-level (always-on) |
| Response-tail ownership | `.claude/rules/core.md` Completion-Tail Audit; `.claude/rules/voice.md` holds the long form for skill authors | Prompt-level (always-on) |
| Reviewer quota removal | `templates/agents/critic.shared.md`, `templates/agents/qa.shared.md`: exhaustive inspection replaces a minimum finding count, mirrored to generated and hand-maintained copies | Prompt-level |
| Verdict/decision scenarios | `evals/agents/critic/`, `evals/agents/qa/`, `evals/agents/orchestrator/` (`verdict-<id>` case directories) scored by `evals/agents/run.py` | Eval harness (manual/CI-optional) |
| Ordinary response-tail scenarios | `tests/evals/completion-terminal-runtime-fixtures.json` scored by `scripts/eval/eval_runtime_parity.py` | Eval harness (manual): installs both rule files into an isolated Claude workspace, grades each reply with a calibrated model grader, and compares against the pre-#5506 rules with `--instructions-ref` |

The principle: **completion is a terminal state, not an invitation to search for or solicit a new objective.** A finding manufactured to satisfy a quota and a question appended to satisfy a habit of helpfulness are the same failure viewed from two sides of one response.

### References

- Issue #5404 (task-completion contract and completion-tail audit).
- `.claude/rules/core.md`, Task Completion Contract and Completion-Tail Audit (ADR-129).
- `.claude/rules/voice.md`, Completion-Tail Audit, long form for skill authors.
- `.claude/skills/avoiding-manufactured-work/SKILL.md` (finding-disposition procedure this pattern reuses rather than duplicates).

---

## 13. State Conflation in a Boolean Guard

### Description

A single boolean condition decides an outcome from an input that holds two or more non-equivalent states, so at least one state is reported as another. The guard runs, the outcome is surfaced, and nothing is hidden. The defect is in the guard's input domain, not in what the guard reveals. Common shapes:

- A job gate written as `result == 'success'` or `result != 'success'`, which folds `failure`, `cancelled`, and `skipped` into one outcome
- An `always()` aggregator that grades a run that was superseded, so `cancelled` is published as `failure`
- A required check that counts `skipped` as not passing, so an intentional path-filter skip blocks a merge
- A gate that scores a downloaded artifact and reads "the artifact never uploaded" as "the scan found problems"
- A truthiness test on a field that can be `false`, `0`, or absent, where each state needs a different outcome

The unifying property: **the guard has one branch where the input has several meanings.** Every state the guard maps to the wrong outcome was a real signal that the guard could not tell apart from its neighbor.

### Trigger

- A gate is written against the state its author was thinking about (the dependency failed) and the other states reach it later (the run was cancelled, the job was skipped, the upload never ran).
- The gate's tests cover success and failure only. Nobody enumerates the full set of values the input can take.
- The wrong outcome looks like a legitimate one, so a reader treats it as noise or as a real failure and does not look for a second state behind it.

### Evidence

- **Issue #5097 and PR #5103** (2026-08-15): five result aggregators ran under `if: always()` and failed on `cancelled` dependency results. Every push that superseded an in-flight run published red `failure` check runs on the old head. Fix: `!cancelled()` guards, pinned by `tests/workflows/test_aggregator_cancellation_guard.py`. See `.project-toolkit/retrospective/2026-08-17-issue-5097-aggregator-cancelled-guard.md`, which first filed this under FM-10 and retracted that in its correction sections.
- **Issue #1168**: branch protection blocked merges because three required checks reported `skipped` after a path filter skipped them on purpose. The required-check rule maps `skipped` to not passing, so an intentional skip and a missing result looked the same. The issue's recommended fix is a pass-through job that reports success when the filter skips the real job.
- **Issue #5104**: `check-blocking-issues` in `.github/workflows/codeql-analysis.yml` runs under `always()` and scores SARIF artifacts. On a cancelled run the artifacts may never upload, so the gate can read a cancelled upstream as a failed scan. See `.project-toolkit/retrospective/2026-09-01-issue-5104-codeql-cancellation-guard.md`, which found no class that fit and pointed at this one.

### Detection

| Mechanism | Where it runs | What it catches |
|-----------|---------------|-----------------|
| Review question: "list every value this input can take; which outcome does each get?" | Review, `/build` exit gate | Unenumerated states |
| `tests/workflows/test_aggregator_cancellation_guard.py` | CI (pytest) | An `always()` aggregator on a PR head with no cancellation guard |
| Table-driven test with one row per input state, including `cancelled`, `skipped`, and absent | `/test` functional gate | Any guard whose states share a branch |
| Falsifiable distinguisher against FM-10: the wrong outcome is visible to the reader | Retrospective classification | Filing a loud conflation under silent suppression |

### Enforcement Pattern

The replacement: **make each distinguishable state an explicit branch with its own outcome.**

| Anti-pattern | Replacement |
|--------------|-------------|
| `if: always()` on an aggregator | `if: ${{ !cancelled() }}` so a superseded run skips, and real failures still run the aggregator |
| `needs.x.result != 'success'` as the only test | Name each result the aggregator accepts (`success`, intentional `skipped`) and each it rejects (`failure`, `cancelled`) |
| A required check that goes `skipped` on a path filter | A pass-through job with the same name that reports success when the filter skips the real job |
| Scoring an artifact without checking it exists | Test for the upstream result first, then score the artifact only when the upstream ran to completion |
| `x or default` or `if not x` on a field with several falsy states | `x is None`, `x is False`, and `x == 0` as separate branches when the outcomes differ |

The principle: **a guard is correct only for the states it names.** Enumerate the input domain in a test with one row per state. A missing row is the defect this class describes.

### Why this is FM-13, not FM-10

FM-10 describes suppression: the execution succeeds, the failure is invisible, and the call site cannot know the operation did not do what its name claims. FM-13 describes conflation: the outcome is visible and loud, and the call site is told something false about which of several real states occurred. The distinguisher is falsifiable. Ask whether a reader of the output knows something went wrong. If yes, the incident is not FM-10. The same guard can fall under both only when it hides one state and mislabels another, and the retrospective must then name both. The fix differs too: FM-10 is fixed by surfacing what was swallowed, FM-13 by adding the branch that separates the states.

### References

- `.project-toolkit/architecture/ADR-117-state-conflation-failure-mode.md`
- `.project-toolkit/retrospective/2026-08-17-issue-5097-aggregator-cancelled-guard.md` (correction sections)
- Issues #5097, #5103, #5139, #5145 (this class), #1168, #5104
- `tests/workflows/test_aggregator_cancellation_guard.py`
- FM-10 (silent defaults), the neighbor this class is distinguished from

---

## 14. Unchecked In-Context Rule Violation

### Description

An agent writes output that breaks a rule already loaded in its context. It runs no check of that output against the rule before it stages or submits it. The cause is the missing check, not a missing read or a wrong model of the rule. The class covers only rules a deterministic tool can test.

### Trigger

- A rule that a deterministic tool can test is in context, and the agent writes or stages output without running that tool first.
- Evidenced for one rule so far, the dash ban (`universal.md` MUST NOT 4). Other testable rules, such as a banned-word list or a filename pattern, are extrapolation until an instance shows up.
- Out of class: a rejection the agent could not predict without running the tool, such as a formatter's output.

### Evidence

- **[`2026-08-21-pr-automerge-goal-session-2.md`](../../.project-toolkit/retrospective/2026-08-21-pr-automerge-goal-session-2.md), Finding 2**: a PR body held an em dash while `universal.md` was loaded all session. `pr_description.py:validate_no_dashes` failed the PR at its first validation run, a CI round. One body edit fixed it.
- **[`2026-08-25-issue-5192-adr-052-036-reciprocity.md`](../../.project-toolkit/retrospective/2026-08-25-issue-5192-adr-052-036-reciprocity.md), Finding 1**: the same rule broke again in another session. The `staged-dash-policy` pre-commit job failed the first commit attempt and named three files. A sweep found six more edited files that were not yet staged. A mechanical substitution fixed all nine. This is a local catch, so it is weaker evidence than the CI instance.
- ADR-116 Decision item 6: PR #6398 closed the dash half of issue #5288 as "already persisted", saying the `voice.md` Quick Self-Review asks about em and en dashes. The 08-25 session still broke the rule while `voice.md` and `universal.md` MUST NOT 4 were in context, so a prompt-level reminder did not prevent it. Whether the cause is the missing check or an un-persisted learning is inferred, not measured.

### Detection

| Mechanism | Where it runs | What it catches |
|-----------|---------------|-----------------|
| `git_hook_policy.py staged-dashes` (`staged-dash-policy` in `lefthook.yml`) | Pre-commit | Em and en dashes in staged files |
| `pr_description.py:validate_no_dashes` | PR validation | Em and en dashes in a PR body |
| ADR-116 Decision item 5: a pre-commit, pre-push, or PR-validation rejection on the first attempt, rule demonstrably in context, mechanical fix diff | Retrospective classification | Instances of this class |

### Enforcement Pattern

None new (ADR-116 Decision item 6). The class is detection-only: the gates above catch the violation one round late. A checker exists: the `technical-writing` skill's [prose self-check procedure](../../.claude/skills/technical-writing/references/prose-self-check.md) runs `prose_lint.py`, which fails on any em or en dash, on a draft before it is submitted. Nothing runs it automatically before staging, so it helps only when the agent invokes it. The missing control is automatic pre-stage enforcement. ADR-116 recorded on 2026-10-13 that no pre-stage dash check exists. PR #6398 closed issue #5288, the check's former owner, without building one. The retrospectives propose a pre-stage check as a learning. No gate backs that proposal. An open-issue search on 2026-11-25 found no owner.

### Why this is FM-14, not FM-1, FM-3, or FM-9

- Against FM-1: the rule was read. The failure is a missing check on the output.
- Against FM-3: the rule has one reading.
- Against FM-9: FM-9 is triggered by a claim of parity with a source that is not quoted. This class is triggered by writing checkable output without running the checker. If an unquoted parity claim is present, classify the case under FM-9.
- Against FM-4 and FM-6: those classes report a claim of verification that did not happen. Here the author made no claim and a gate caught the output.

### References

- [ADR-116](../../.project-toolkit/architecture/ADR-116-unchecked-in-context-rule-violation-failure-mode.md)
- Issue #7643 (owner acceptance), issue #5300 (the request for the ADR), issue #5307 finding 5
- Issue #5288 and PR #6398, the closed owner of the pre-stage dash check
- [`.claude/rules/universal.md`](../../.claude/rules/universal.md) MUST NOT 4, [`.claude/rules/voice.md`](../../.claude/rules/voice.md) "No Em Dashes Or En Dashes"

---

## Using This Document

### When to Read

- Before authoring or editing a protocol requirement. Each pattern above is a failure mode the new requirement MUST avoid.
- During retrospective analysis. Map the observed incident to one of the patterns above before proposing remediation.
- During ADR review. A proposal that adds a trust-based requirement MUST explain why verification is not feasible.

### When to Update

- A new pattern emerges. Document it with the same shape: description, trigger, evidence, detection, enforcement.
- An existing pattern has new evidence. Append the retrospective to its evidence list.
- An enforcement pattern is obsoleted by a better mechanism. Update the table and reference the ADR that supersedes it.

### Related Documents

- `PROTOCOL-ANTIPATTERNS.md`: theoretical foundation (trust vs verification).
- `CONSENSUS.md`: algorithms invoked when patterns 5 and 6 apply.
- `SECURITY-REVIEW-PROTOCOL.md`: enforcement for pattern 8.
- `templates/agents/implementer.shared.md`: gates that prevent patterns 1 and 2.
- ADR-007, ADR-008, ADR-014, ADR-023, ADR-026: decisions that encode these enforcement patterns.
