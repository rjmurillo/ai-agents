# autoplan

Routes a request that names no skill to the right skill, lifecycle command, or agent chain. It applies sensible defaults and stops only for decisions that are yours. You get one summary block at the end.

## When to use it

- You have a concrete request and do not want to pick from the full skill catalog, such as "why is CI failing", "investigate the flaky test", or "redo the login fix properly".
- You say `/autoplan`, `do it`, `handle it`, `figure this out`, or `your call`.
- You are unsure how to approach a problem: see [Cynefin classification](#cynefin-classification).
- You want the route reported before it runs: `figure this out` and `your call` classify first, then report the route.

## When not to use it

- You name a specific skill or lifecycle command: invoke that skill directly. An explicitly named, installed skill always wins.
- You want multi-agent coordination for work you already know spans several domains: use the [`orchestrator`](../agents/orchestrator.md) agent. Autoplan routes to it, and it never routes back.
- You have an approved plan file to run or resume: use the planner workflow mode of [`plan`](plan.md).

## Quick start

This skill is the toolkit's router for requests that name no skill. In Claude Code, after a plugin install, run:

```text
/project-toolkit:autoplan fix the flaky retry test in tests/test_sync_job.py
```

On other hosts, name it in your prompt:

```text
Use the /autoplan skill to fix the flaky retry test in tests/test_sync_job.py.
```

The agent also loads it on its own when your request names no skill.

Autoplan reads your repository's stack first, then classifies the request by intent and size. It runs the chosen route with defaults applied. It ends with a final gate summary.

> [!NOTE]
> Another toolkit, gstack, ships an unrelated skill also called `autoplan`. In a catalog that has both, use the qualified name `project-toolkit:autoplan` for this router.

## What you get

Every run ends with one summary block, not a stream of narration:

| Item | Contents |
| --- | --- |
| Route taken | The route and why, in one line |
| Auto-decided items | A count of mechanical defaults, plus each taste decision with a one-line rationale |
| Open sovereignty questions | Decisions that need you, with 2 to 3 options and trade-offs |
| Evidence | Tests run and their counts, gates passed, artifacts produced |

Decisions fall into three classes. Mechanical decisions have one defensible answer (run tests, fix lint, sync a mirror) and are made silently. Taste decisions have low reversal cost (naming, small refactor shape) and are made, then surfaced in the final gate. Sovereignty decisions (architecture, new ADRs, breaking changes, security posture, anything external or irreversible) stop the run and ask you.

## Advanced use

**Phases.** Phase 0 recon reads the target repository's own signals (`CONTRIBUTING*`, `AGENTS.md`, `CLAUDE.md`, build manifests, test layout) so plans match the detected stack. For an issue URL, it also checks for an in-flight pull request with `check_existing_pr_for_issue.py` from the `github` skill. Only exit `0` clears new work; exit `1` means an open PR claims the issue, and exits `2` to `4` stop and report.

**Public API work.** This applies when the work adds, changes, or fixes the API of a .NET library that others reference, or an HTTP contract with outside callers. It does not apply when the only callers are built and deployed with the code. At any size tier, the design must pass design review before `build` starts. For a bug, `debug` first proves the cause, then the design passes review, and then `debug` applies the fix. Autoplan also names the matching reference in [`software-engineering-library`](software-engineering-library.md) in the brief for each stage that runs. The stages are spec, plan, design, design review, build, test, review, and ship.

Before classification, Autoplan reads the decision procedure and establishes the baseline and closure conditions for authorized improvements. It applies Continuous Evolution through the selected route after any required route announcement. Before editing an existing skill's behavior, confirm an independent paired evaluator is available, freeze independent cases, and score the incumbent baseline. Its gate must pass before commit: [`skillopt`](skillopt.md) for optimization, or the applicable no-regression evaluator for other edits. Hermes users need the `project-toolkit-authoring` pack for `skillopt` or an approved equivalent evaluator.

**Size tiers.** Phase 1 picks the smallest honest tier:

| Tier | Signal | Pipeline |
| --- | --- | --- |
| Trivial | One known file, no contract or shared-template change | Fix, test, commit |
| Standard | Bounded change on an existing surface | `/build`, `/test`, `/review`, `/ship` |
| Feature | New capability or ambiguous requirements | `/spec`, `/plan`, then the Standard chain |

When unsure, it starts one tier down and escalates on evidence.

**Routing table.** Phase 2 maps intents to destinations, for example: bugs go to [`debug`](debug.md) (or [`analyze`](analyze.md) where `debug` is not installed), which hands a large fix to [`build`](build.md); PR and issue operations go to [`github`](github.md); review threads go to [pr](pr.md); merge conflicts go to the [`merge-resolver`](../agents/merge-resolver.md) agent; "push, ship, open a PR" goes to [`ship`](ship.md); "what do we know about X" goes to [`memory-search`](memory-search.md). Multi-domain work goes to the [`orchestrator`](../agents/orchestrator.md) agent. The full table is in the source file.

**Long-tail resolver.** When a single-domain request matches no table row, Phase 2b runs `resolve_route.py`. It reads local `SKILL.md` frontmatter and prints one JSON line. It opens no network connection. Run it from the root of a checkout:

```bash
uv run python .claude/skills/autoplan/scripts/resolve_route.py --help
```

Flags: `--request REQUEST` (required) and a repeatable `--skills-root PATH[=NAMESPACE]`. Exit `0` covers any resolution, including `none`. Exit `2` is a config or usage error, such as a missing skills root or PyYAML module.

The JSON `kind` field tells autoplan what to do:

| `kind` | Action |
| --- | --- |
| `explicit` | Invoke `route`; the request already named it |
| `orchestrator` | Delegate to the `orchestrator` agent |
| `specialist` | Invoke `route`, the one eligible skill that matched |
| `ambiguous` | Ask you to pick from `candidates` |
| `none` | Fall through to the lifecycle chain, or the `orchestrator` agent |

**Precedence.** An explicitly named skill wins, then a table row, then the resolver, then the lifecycle chain, then the orchestrator. The router never routes to itself.

**References.** The skill ships `decision-procedure.md` (the six-step walk from scope to terminal), `golden-age.md` (task-compression table), and `writing-style-and-confusion-protocol.md`. Five `orchestrator-*.md` files serve the orchestrator agent, not this router.

## Cynefin classification

Autoplan also classifies a problem into a Cynefin domain (Clear, Complicated, Complex, Chaotic, or Confusion) and recommends the response that fits. It stops you from analyzing a problem that needs experiments, or experimenting on one that needs a procedure. Ask autoplan to classify a problem (for example `classify this problem` or `is this complex or complicated`), or read the procedure directly. The skill description does not advertise this, so the request works only once autoplan is selected. Use it when you are unsure whether to analyze, experiment, or act, face analysis paralysis, or your team disagrees on researching more versus building. The procedure lives in `references/cynefin-classifier.md`.

If you have a concrete proposal to challenge, or a Complicated problem with a decision to validate, use [`decision-critic`](decision-critic.md) instead.

| Domain | Cause and effect | Response |
| --- | --- | --- |
| Clear | Obvious to everyone | Sense, categorize, respond. Apply best practice. |
| Complicated | Experts can find it | Sense, analyze, respond. Get expert analysis, then act. |
| Complex | Known only in hindsight | Probe, sense, respond. Run safe-to-fail experiments. |
| Chaotic | No time to analyze | Act, sense, respond. Stabilize first. |
| Confusion | Not enough information | Gather information and reclassify. |

The output has these parts: the restated problem, the domain, confidence (`HIGH`, `MEDIUM`, or `LOW`), a rationale, a response strategy, recommended actions, a pitfall warning, and related considerations (temporal, boundary, compound). For a compound problem, split it into sub-problems, classify each, and order the work: Chaotic first, then Clear, then Complicated, then Complex.

Run the classifier from the root of a checkout of this repository:

```bash
uv run python .claude/skills/autoplan/scripts/classify.py --problem "Choose a queue for the new service" --context "Team of 4, Azure" --json
```

| Flag | Meaning |
| --- | --- |
| `--problem` | Required. Description of the problem. |
| `--context` | Extra context about constraints and environment. |
| `--json` | Output JSON instead of markdown. |

| Exit code | Meaning |
| --- | --- |
| 0 | Classification complete |
| 1 | Invalid arguments |
| 2 | Insufficient information (Confusion domain) |

Exit 2 is a valid Confusion classification when the script printed one and stderr has no `ptk_run:` line. A `ptk_run:` line means the launcher failed and nothing was classified.

Escalate to a human decision-maker when confidence is `LOW`, the problem sits on a domain boundary, stakes are high (production, security, data), the result contradicts team consensus, or a Chaotic problem has no runbook. Suggested handoffs: [`decision-critic`](decision-critic.md) after a Complicated result, the [`plan`](plan.md) skill to design experiments after a Complex result, the `architect` agent for Complicated architecture decisions, and the `analyst` agent for Confusion.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`spec`](spec.md), [`plan`](plan.md), [`build`](build.md), [`ship`](ship.md): the lifecycle chain autoplan routes feature work through.
- [`orchestrator`](../agents/orchestrator.md): the destination for multi-domain work.
- [`buy-vs-build-framework`](buy-vs-build-framework.md): runs the Cynefin classification when the domain is unclear.
- [`decision-critic`](decision-critic.md): validates a decision after classification.
- [`analyst`](../agents/analyst.md): investigates Confusion.
- Source: [`SKILL.md`](../../src/claude/skills/autoplan/SKILL.md)
- References: [`decision-procedure.md`](../../src/claude/skills/autoplan/references/decision-procedure.md), [`cynefin-classifier.md`](../../src/claude/skills/autoplan/references/cynefin-classifier.md), [`cynefin-deep-dive.md`](../../src/claude/skills/autoplan/references/cynefin-deep-dive.md), [`domain-transitions.md`](../../src/claude/skills/autoplan/references/domain-transitions.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
