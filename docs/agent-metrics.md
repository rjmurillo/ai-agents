# Agent Invocation Metrics

## Purpose

This document defines the 8 key metrics for measuring agent system health, effectiveness, and adoption. These metrics enable data-driven decisions about agent system evolution.

## The 8 Key Metrics

### Metric 1: Invocation Rate by Agent

**Description**: How often each agent is used relative to others.

**Formula**:

```text
Invocation Rate = (Agent invocations) / (Total all agent invocations) * 100
```

**Measurement Method**:

- Parse commit messages for agent references
- Parse PR descriptions for agent mentions
- Track orchestrator routing decisions

**Targets**:

| Agent Type | Target Rate |
|------------|-------------|
| Orchestrator | 80%+ of multi-domain tasks |
| Security | 100% of security-critical changes |
| Other agents | Proportional to task type distribution |

**Dashboard Display**: Pie chart showing distribution.

---

### Metric 2: Agent Coverage

**Description**: Percentage of commits that involved agent review.

**Formula**:

```text
Coverage = (Commits with agent reference) / (Total commits) * 100
```

**Measurement Method**:

- Search commit messages for agent patterns
- Check PR descriptions for agent review sections
- Review conventional commit tags

**Detection Patterns**:

```regex
# Commit message patterns
(?i)(security agent|architect agent|implementer agent)
(?i)reviewed by:?\s*(security|architect|analyst)
(?i)agent:\s*\w+
```

**Targets**:

| Code Type | Target Coverage |
|-----------|-----------------|
| All commits | 50% baseline |
| Security-critical | 100% |
| Multi-domain changes | 90% |

---

### Metric 3: Shift-Left Effectiveness

**Description**: Issues caught during agent review vs. PR review vs. production.

**Formula**:

```text
Shift-Left % = (Issues caught by agents) / (Total issues) * 100
```

**Issue Categories**:

| Category | When Caught | Target |
|----------|-------------|--------|
| Pre-implementation | Agent review | 80% |
| PR review | Bot/human review | 15% |
| Production | Incident | 5% |

**Measurement Method**:

- Track issues tagged with "caught-by-agent"
- Track PR review comments requiring changes
- Track production incidents

**Current Baseline**: 0% (CWE-78 incident caught in PR review, not pre-impl)

---

### Metric 4: Infrastructure Code Review Rate

**Description**: Percentage of infrastructure changes that received security agent review.

**Formula**:

```text
Review Rate = (Infra commits with security review) / (Total infra commits) * 100
```

**Infrastructure Patterns**:

```text
.github/workflows/*
lefthook.yml
build/scripts/*
Dockerfile*
docker-compose*
*.tf, *.tfvars
```

**Measurement Method**:

- Identify commits touching infrastructure patterns
- Check for security agent reference
- Use security detection utility output

**Targets**:

| Metric | Baseline | Target |
|--------|----------|--------|
| Review rate | 0% (pre-Issue #9) | 100% |
| Alert compliance | N/A | 90% response to warnings |

---

### Metric 5: Usage Distribution by Agent

**Description**: Which agents are most/least utilized.

**Purpose**:

- Identify underutilized agents (consolidation candidates)
- Identify overworked agents (specialization candidates)
- Validate routing algorithm effectiveness

**Display**: Monthly trend chart per agent.

**Analysis Triggers**:

| Observation | Action |
|-------------|--------|
| Agent < 5% usage for 3 months | Review for consolidation |
| Agent > 30% usage | Review for specialization |
| Usage spike | Investigate cause |

---

### Metric 6: Agent Review Turnaround Time

**Description**: How long agent review takes.

**Formula**:

```text
Turnaround = (Review completion time) - (Review request time)
```

**Measurement Method**:

- Manual tracking via timestamps in agent output
- PR timeline analysis
- Session duration analysis

**Targets**:

| Review Type | Target Time |
|-------------|-------------|
| Quick review (single file) | < 5 minutes |
| Standard review | < 30 minutes |
| Comprehensive review | < 2 hours |

**ROI Analysis**:

```text
Value = (Time saved from caught issues) - (Review turnaround time)
```

---

### Metric 7: Vulnerability Discovery Timeline

**Description**: When security issues are discovered in the development lifecycle.

**Categories**:

| Phase | Definition | Target % |
|-------|------------|----------|
| Agent review | Caught during pre-implementation agent review | 80% |
| PR review | Caught during PR review (bot or human) | 15% |
| Production | Discovered in production/incident | 5% |

**Measurement Method**:

- Tag security issues with discovery phase
- Review incident reports
- Analyze PR review comments

**Current State**:

- CWE-78 incident: Discovered in PR review (0% agent, 100% PR)
- Target: 80% agent, 20% PR, 0% production

---

### Metric 8: Compliance with Agent Policies

**Description**: Are agent usage policies being followed?

**Policies Tracked**:

| Policy | Measurement |
|--------|-------------|
| Orchestrator for multi-domain | % of multi-domain tasks using orchestrator |
| Security for infrastructure | % of infra changes with security review |
| QA after implementation | % of implementer outputs followed by QA |
| Conventional commits | % of commits following conventions |

**Targets**:

| Policy | Target Compliance |
|--------|-------------------|
| Orchestrator usage | 80% |
| Security review | 100% for critical, 80% for high |
| QA validation | 90% |
| Commit conventions | 100% |

---

## Measurement Implementation

### Data Collection

#### Commit Analysis

```bash
# Count commits with agent references
git log --oneline --grep="agent" | wc -l

# Count infrastructure commits using the canonical detection patterns
uv run python .claude/skills/observability/scripts/collect_metrics.py \
  --since 30 --output json |
  jq '.metric_4_infrastructure_review.infrastructure_commits'
```

#### PR Analysis

```bash
# List PRs with security review checked
gh pr list --json title,body | jq '.[] | select(.body | contains("Security agent"))'
```

### Collection Schedule

| Metric | Collection Frequency | Aggregation |
|--------|---------------------|-------------|
| Invocation rate | Per commit | Weekly |
| Coverage | Per commit | Weekly |
| Shift-left | Per issue | Monthly |
| Infrastructure review | Per commit | Weekly |
| Usage distribution | Per session | Monthly |
| Turnaround time | Per review | Weekly |
| Vulnerability timeline | Per security issue | Monthly |
| Policy compliance | Per task | Weekly |

---

## Dashboard Template

See: `.project-toolkit/metrics/dashboard-template.md`

## Baseline Report

See: `.project-toolkit/metrics/baseline-report.md`

## CI Integration

See: `.github/workflows/agent-metrics.yml`

---

## Related Documents

- [Dashboard Template](../.project-toolkit/metrics/dashboard-template.md)
- [Baseline Report](../.project-toolkit/metrics/baseline-report.md)
- [Workflow Coalescing Metrics](../.project-toolkit/metrics/workflow-coalescing.md)
- [Agent PR Intervention Metrics](../.project-toolkit/metrics/agent-pr-intervention.md)
- [Orchestrator Routing Algorithm](./orchestrator-routing-algorithm.md)
- [Agent Governance](./agent-governance.md)

---

## Extended Metrics

### Metric 9: Workflow Coalescing Effectiveness

**Description**: Percentage of workflow runs successfully cancelled vs. running in parallel due to race conditions.

**Formula**:

```text
Coalescing Effectiveness = (Cancelled Runs / (Cancelled Runs + Parallel Runs)) * 100
```

**Measurement Method**:

- Query GitHub Actions API for workflow runs
- Detect overlapping runs in same concurrency group
- Classify as cancelled (successful coalescing) or parallel (race condition)

**Targets**:

| Metric | Target |
|--------|--------|
| Coalescing effectiveness | 90%+ |
| Race condition rate | <10% |
| Avg cancellation time | <5 seconds |

**Dashboard Display**: Line chart showing effectiveness over time, table of race condition incidents.

**Related**:

- Script: `.github/scripts/Measure-WorkflowCoalescing.ps1`
- Report: `.project-toolkit/metrics/workflow-coalescing.md`
- Workflow: `.github/workflows/workflow-coalescing-metrics.yml`
- ADR: [ADR-026](../.project-toolkit/architecture/ADR-026-pr-automation-concurrency-and-safety.md)

### Metric 10: Agent PR Intervention

**Description**: How often a human had to step in on a PR an agent wrote, for PRs created in the trailing 30 days, split by merged, unmerged, and open.

**Formula**:

```text
Zero-Intervention Rate = (Agent PRs with 0 interventions / Agent PRs in the row) * 100
```

**Definitions**:

- Agent-authored PR: the author is a `repository` bot in `.github/bot-authors.yml`, or the repository owner opened it and the body carries the `Generated with [Claude Code]` trailer. Agent PRs here are opened under the owner's login, so the author alone misses almost all of them. The trailer is trusted only on the owner's PRs, because anyone can type it.
- Intervention: a review thread whose first comment is by a non-bot, or a `CHANGES_REQUESTED` review by a non-bot. A bot is an actor GitHub types as a bot, or a login listed in `bot-authors.yml`.
- Not an intervention: any bot activity, replies inside a bot-opened thread, an approval with no comment, and issue-level comments. A deleted account counts as human, so it can never hide an intervention.

**Measurement Method**: GitHub PR events only, read in full by cursor. Session logs are not a source, because session log creation is discontinued. Iterations before the first intervention are therefore not measured.

**Targets**: None. This is a baseline.

**Related**:

- Script: `scripts/agent_pr_intervention_metrics.py`, run as `scripts/update_reviewer_signal_stats.py --agent-intervention`
- Report: `.project-toolkit/metrics/agent-pr-intervention.md`, with the full definitions and known limits
- Workflow: none. `.github/workflows/update-reviewer-stats.yml` was deleted on 2026-11-25, so this report no longer refreshes. Run the script by hand.
- Issue: #7154

## Offline run quality

Put one completed Claude Code JSONL transcript per run under
`archive/GROUP/RUN.jsonl`. Use a public team or project alias for GROUP.
Include each run once. The judge reads only these two directory levels and
skips symlinks. It runs independently of agents and sends no feedback.

```sh
uv run python -m scripts.metrics.run_quality archive --size 100 --seed 0
```

The command prints JSON to stdout. It ranks relative paths by seeded hash
and takes up to 100 runs by default, without replacement. Keep the archive
and seed fixed to reproduce a sample. Small groups can be absent.

- `redundant_tests` counts each consecutive repeat of a successful test
  command in the same shell tool. Three identical successes count twice.
  The judge recognizes common runners such as pytest, npm test and cargo test.
  It can miss reruns after reads and flag intentional flake checks.
- `failed_retry` counts repeated failures with the same tool input and error
  fingerprint under the shared failure classifier.

The transcript adapter pairs tool calls with results in result order and
ignores sidechains, duplicate IDs and unmatched calls. Invalid JSON or a
sampled file without completed calls stops the report with exit code 2.

For each mode, compare `affected_runs` with `runs` in each group and across
the sample. Their ratio is `run_fraction`. The organization rate weights each
sampled run equally. `occurrences` counts all hits. Review the signals before
drawing conclusions about wasted work. The sample lists group aliases,
counts and SHA-256 IDs of UTF-8 relative paths with forward slashes.
It excludes commands, filenames and tool output.

---

*Document Version: 1.0*
*Created: 2025-12-13*
*GitHub Issue: #7*
