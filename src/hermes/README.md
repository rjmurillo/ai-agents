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
- `api-doc-authoring`
- `benchmark-models`
- `build`
- `code-qualities-assessment`
- `doc-accuracy`
- `dx-review`
- `execution-plans`
- `git-advanced-workflows`
- `github`
- `maintainer-review`
- `merge-resolver`
- `modernize`
- `orphan-ref-validator`
- `plan`
- `pr-babysit`
- `pr-comment-responder`
- `push-pr`
- `quality-grades`
- `research`
- `reviewer-findings`
- `steering-matcher`
- `sync`
- `takeover`
- `test`
- `validate-pr-description`

## project-toolkit-quality

Project Toolkit skills for security and reliability engineering, code and documentation standards, metrics, and independent model review.

- `chaos-experiment`
- `destructive-change-safety`
- `fix-markdown-fences`
- `llm-council`
- `metrics`
- `observability`
- `security-review`
- `slo-designer`
- `sol-loop`
- `technical-writing`

## project-toolkit-knowledge

Project Toolkit skills for memory, context, decisions, requirements, strategy, and documentation.

- `adr-generator`
- `autoplan`
- `avoiding-manufactured-work`
- `business-strategy`
- `buy-vs-build-framework`
- `checkpoint`
- `chestertons-fence`
- `codebase-documenter`
- `context-gather`
- `context-hub-setup`
- `decision-critic`
- `decision-question`
- `domain-design`
- `evidence-provenance`
- `memory`
- `panning-for-gold`
- `pre-mortem`
- `programming-advisor`
- `prompt-engineer`
- `reflect`
- `requirements-interview`
- `retrospective`
- `software-engineering-library`
- `spec`
- `using-serena-symbols`
- `work-operating-model`

## project-toolkit-authoring

Project Toolkit skills for creating, measuring, and tuning skills, context placement, and agent prose.

- `context-optimizer`
- `prose-self-check`
- `skill-bootstrap`
- `skillforge`
- `skillify`
- `skillopt`

## project-toolkit-azure-devops

Project Toolkit skills for Azure DevOps pipeline validation and OneBranch pipeline image updates.

- `pipeline-validator`
- `windows-image-updater`

## Excluded skills

These skills ship in no pack.

- `adr-review`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `cva-analysis`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `memory-gate`: Refers to excluded skill(s): memory-search.
- `memory-maintenance`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `memory-reflexion`: Refers to excluded skill(s): memory-maintenance and memory-search.
- `memory-search`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `planner`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).
- `review`: Runs the CWE-78 scanner, which the Hermes pack of security-review omits (excludedFiles).
- `ship`: Refers to excluded skill(s): review.
- `skill-doctor`: The bundled renderer asset exceeds Hermes' 1 MiB per-file limit.
- `stuck-detection`: plugin_guard returns dangerous for this skill (ADR-115 Decision 6).

## Excluded files

These files of a shipped skill ship in no pack.

- `build/references/rule-code-quality.md`: Folded path rule; references observability in the quality pack.
- `build/references/rule-csharp.md`: Folded path rule kept out of Hermes pack budget (PR #7541).
- `build/references/rule-powershell.md`: Folded path rule kept out of Hermes pack budget (PR #7541).
- `pr-comment-responder/references/rule-lossless-queue-reads.md`: Folded path rule kept out of Hermes pack budget (PR #7541).
- `push-pr/references/rule-push-lock.md`: Folded path rule kept out of Hermes pack budget (PR #7563).
- `retrospective/scripts/copilot_journal.py`: Needs the skill-doctor parser, which Hermes does not ship, so --journal always reports unavailable there.
- `security-review/references/security-scan.md`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/references/vulnerability-patterns.md`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/scripts/scan_bash_heredoc.py`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/scripts/scan_bash_lexer.py`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/scripts/scan_constants.py`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/scripts/scan_format.py`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/scripts/scan_patterns.py`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `security-review/scripts/scan_vulnerabilities.py`: Part of the CWE-78 scanner, which Hermes never shipped: plugin_guard rated it dangerous (ADR-115 Decision 6).
- `test/references/rule-testing.md`: Folded path rule kept out of Hermes pack budget (PR #7563).
