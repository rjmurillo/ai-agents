# Hermes plugin packs

Each folder below is a portable Agent Plugins v1 package for Hermes.
A pack holds the skills listed under it and one copy of `lib/`.
No skill links to a script, reference, or other support file in another pack by path.
Some skills name a skill or script from another pack.
Install every pack for the full set.

## project-toolkit-delivery

Project Toolkit skills for GitHub pull request work, planning, build, test, and review gates.

- `agent-harness-reference`
- `ai-agents-external-claims`
- `analyze`
- `build`
- `code-qualities-assessment`
- `dx-review`
- `git-advanced-workflows`
- `github`
- `merge-resolver`
- `orphan-ref-validator`
- `plan`
- `pr`
- `quality-grades`
- `research`
- `review`
- `security-scan`
- `ship`
- `steering-matcher`
- `sync`
- `test`
- `validate-pr-description`

## project-toolkit-quality

Project Toolkit skills for security and reliability engineering, code and documentation standards, metrics, and independent model review.

- `benchmark-models`
- `chaos-experiment`
- `codeql-scan`
- `destructive-change-safety`
- `llm-council`
- `observability`
- `security-review`
- `slo-designer`
- `sol-loop`
- `technical-writing`
- `threat-modeling`

## project-toolkit-knowledge

Project Toolkit skills for memory, context, decisions, requirements, strategy, and documentation.

- `adr-generator`
- `autoplan`
- `avoiding-manufactured-work`
- `business-strategy`
- `buy-vs-build-framework`
- `chestertons-fence`
- `decision-critic`
- `decision-question`
- `domain-design`
- `evidence-provenance`
- `memory`
- `panning-for-gold`
- `pre-mortem`
- `programming-advisor`
- `prompt-engineer`
- `retrospective`
- `software-engineering-library`
- `spec`
- `using-serena-symbols`
- `work-operating-model`

## project-toolkit-authoring

Project Toolkit skills for creating, measuring, and tuning skills, context placement, and agent prose.

- `context-optimizer`
- `skill-bootstrap`
- `skillforge`
- `skillify`
- `skillopt`

## project-toolkit-azure-devops

Project Toolkit skill for Azure DevOps pipeline validation.

- `pipeline-validator`

## Excluded skills

These skills ship in no pack.

- `adr-review`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `cva-analysis`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `debug`: The skill refers to the stuck-detection and memory-search skills, which are excluded (ADR-115 Decision 6).
- `friction`: The skill calls the github skill, so it belongs in delivery. Its 6 files would bring delivery to 402 against the 399-file budget (ADR-115 Decision 6, #7591).
- `memory-search`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `receipts`: The skill reads Claude Code and Copilot CLI transcripts, and Hermes writes neither (ADR-115 Decision 6).
- `skill-doctor`: The bundled renderer asset exceeds Hermes' 1 MiB per-file limit.
- `stuck-detection`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).

## Excluded files

These files of a shipped skill ship in no pack.

- `ai-agents-external-claims/references/measured-effect-claims.md`: Protocol for claims about our own measured effects. The delivery pack sits at its 399-file budget, so Hermes leaves it out (ADR-115 Decision 6, #7591).
- `build/references/anti-patterns-and-extension.md`: Low-traffic build reference kept out of Hermes to preserve delivery pack headroom (ADR-115 Decision 6, #7591).
- `build/references/rule-code-quality.md`: Folded path rule; references observability in the quality pack.
- `build/references/rule-csharp.md`: Folded path rule kept out of Hermes pack budget (PR #7541).
- `build/references/rule-powershell.md`: Folded path rule kept out of Hermes pack budget (PR #7541).
- `github/EXTENSIONS.md`: List of evaluated gh extensions that no file of the skill links to. Kept out of Hermes to preserve delivery pack headroom (ADR-115 Decision 6, #7897).
- `github/references/copilot-prompts.md`: Low-traffic guide to @copilot directives, linked only from the skill's reference table. Kept out of Hermes to preserve delivery pack headroom (ADR-115 Decision 6, #7897).
- `plan/scripts/planner/executor.py`: The planner skill never shipped to Hermes (ADR-115 Decision 6 excluded it); its scripts stay out after the fold into plan (ADR-131 Amendment 2026-12-08).
- `plan/scripts/planner/planner.py`: The planner skill never shipped to Hermes (ADR-115 Decision 6 excluded it); its scripts stay out after the fold into plan (ADR-131 Amendment 2026-12-08).
- `pr/references/rule-lossless-queue-reads.md`: Folded path rule kept out of Hermes pack budget (PR #7541).
- `pr/references/takeover-upstream-sync.md`: Provenance note for maintainers of the takeover fork; its slot in the full delivery pack goes to lib/github_core/baseline_freshness.py (issue #7896).
- `retrospective/scripts/copilot_journal.py`: Needs the skill-doctor parser, which Hermes does not ship, so --journal always reports unavailable there.
- `review/resources/citation-preflight.md`: The page for citation_preflight.py, which Hermes leaves out (#7880).
- `review/resources/review-reference-notes.md`: Hermes omits the script reference notes to preserve space in the delivery pack (ADR-115 Decision 6, #7591).
- `review/scripts/citation_preflight.py`: Runs a checker that only the reviewed repository can hold; `/review` skips the step when the script is absent. Kept out to stay inside the 399-file delivery budget (ADR-115 Decision 6, #7880).
- `test/references/rationale-and-maintenance.md`: Low-traffic test reference kept out of the full Hermes delivery pack until the owner rules on the pack layout (issue #7591).
- `test/references/rule-testing.md`: Folded path rule kept out of Hermes pack budget (PR #7563).
