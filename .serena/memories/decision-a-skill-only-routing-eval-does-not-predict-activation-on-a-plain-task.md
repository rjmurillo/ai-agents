# A skill-only routing eval does not predict activation on a plain task

**Category**: Eval design, skill activation
**Source**: SWE-bench Verified A/B baseline, 2026-11-28 and 2026-11-29, [#7914](https://github.com/rjmurillo/ai-agents/issues/7914).

## Question

Does high skill routing accuracy establish that skills activate during ordinary coding tasks?

## Conventional answer

A model that can select the right skill on a paraphrased request can route a plain coding request through that skill. ADR-078 describes `autoplan` as firing implicitly on any concrete request that names no skill.

## First-principles position

Selection among skills and the decision to invoke a skill at all are different tests. A model with edit tools can perform the task directly. A test with only the `Skill` tool cannot measure that choice.

## Evidence with limits

Surprise: the routing eval reported Sonnet accuracy of 0.953 and 0.947 over 340 queries (2026-11-26). The SWE-bench eval observed zero `Skill` calls in 330 Sonnet-only toolkit runs (2026-11-28 and 2026-11-29).

- The routing runner passes `--tools Skill` in `evals/skill-description-routing/route_cli.py`. Its report is `evals/reports/skill-description-routing-2026-11-26.md`.
- The SWE-bench study used Claude Code 2.1.332, with ordinary coding tools. Of the 330 runs, 45 named the router in the prompt. The other 285 made no `Skill` call, including no `autoplan` call. The shipped toolkit tree was `2bec8b73e2` (2026-11-28); other arms used rule copies, a template, a smaller catalog, or a lifted cap.
- All 62 `Skill` calls in the study came from messages served by `gpt-6.2-sol`, not the requested Sonnet model. Those calls cannot establish Sonnet activation.
- The 40-task plugin-only comparison resolved 34 tasks in each arm, with median tokens per task of 86,930 for base and 175,409.5 for toolkit (2026-11-28 and 2026-11-29). This is one slice, one run per arm, and no estimate of repeated-run variance.
- Limits: the two studies differ in tasks, tools, and catalog. They do not isolate the cause of non-activation. The observations do not establish a general result for other models, interactive sessions, or review and PR work.

## Decision

Retain routing accuracy as a selection metric. Establish activation on plain task prompts with edit tools available, audit the model of each assistant message, and score delivered work apart from invocation. A forced call is a diagnostic, not evidence of spontaneous activation. The program gate in #7914 needs a paired base-versus-toolkit test after availability and activation pass. A better listing or more calls alone does not prove a net improvement.

Related evidence:

- `evals/reports/swe-bench-verified-toolkit-ab-2026-11-29.md`
- `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`
- `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md`
- `.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md`
- [Historical control ablation](decisions/decision-always-loaded-files-added-one-accepted-task-at-nearly-double-the-cost.md)
- [Instruction budget gate](decision-the-instruction-budget-gate-already-exists.md)
- [Passive context threshold](decisions/decision-a-borrowed-passive-context-threshold-was-exceeded-12x-with-no-gate.md)
- 2026-12-24: activation is not zero on short PR prompts. See [the newer record](decision-skills-start-on-short-pr-prompts-and-eval-wording-suppresses-them.md).
