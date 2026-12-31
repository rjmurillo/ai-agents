# GitHub Actions Cost Governance

## Overview

This document establishes cost governance policies for GitHub Actions usage to ensure sustainable CI/CD operations within budget constraints.

**Target**: Monthly GitHub Actions costs under $100 USD
**Current baseline** (December 2025): $243.55

### Read the usage report correctly

The metered usage report shows list price, not money owed. This repository is
public, and GitHub does not charge for
[standard runners in public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
Every GitHub Actions runner figure on this page, usage or savings, is list price
for the same reason. Artifact storage has a separate allowance, so this rule does
not cover the storage figure.

- In December 2026 the report showed about $3,900 for this repository (read on
  2026-12-30). A list-price model of the jobs from 12-28 and 12-29 came within 3%
  of the report for those two days.
- GitHub does charge for standard runners in private repositories.
- A larger runner is billed in a public repository too. Do not add one without
  approval.
- The $100 target, the alerts, and the emergency steps on this page are for the
  cost on the invoice. Do not start them because of a list price.

By that pricing rule, a cut in standard runner minutes here does not lower an
invoice. Nobody checked this against a net invoice. A cut lowers wait time and
queue length. Path filters and concurrency groups still help with that.

## Cost Optimization Strategy

### 1. Runner Selection (ADR-014)

**Policy**: Use ARM runners for all Linux workloads.

| Runner Type | Use Case | Cost Impact |
|-------------|----------|-------------|
| ubuntu-24.04-arm | Default for Linux jobs | 37.5% savings vs x64 |
| ubuntu-latest (x64) | Exception only (document justification) | Baseline cost |
| windows-latest | Windows-specific workloads only | Higher cost, unavoidable |

**Savings**: ~37.5% reduction on Linux workflows = $1,800/year

### 2. Artifact Storage (ADR-015)

**Policy**: Minimize retention periods to operational needs.

| Artifact Type | Retention Period | Justification |
|---------------|------------------|---------------|
| Temporary operational | 1 day | Handoff between jobs in same workflow |
| Test results | 7 days | Debugging window for recent failures |
| Metrics reports | 7 days | Review window; historical data in git |
| Long-term compliance | 30+ days | Exception only (document regulatory requirement) |

**Savings**: ~80% reduction in artifact storage costs = $150/year

### 3. Workflow Execution (ADR-016)

**Policy**: Prevent unnecessary and duplicate workflow runs.

#### Path Filters

All workflows must use path filters to restrict execution to relevant file changes:

```yaml
on:
  push:
    paths:
      - 'relevant-path/**'
      - '.github/workflows/this-workflow.yml'
```

**Exceptions**:

- Issue-triggered workflows (no files changed)
- PR workflows with internal path filtering (dorny/paths-filter)
- Workflows that analyze entire repository

#### Concurrency Groups

All workflows must implement concurrency control:

```yaml
concurrency:
  group: workflow-name-${{ github.ref || github.event.issue.number }}
  cancel-in-progress: true  # false for issue-based workflows
```

**cancel-in-progress: true** for:

- Branch/PR workflows (rapid commits should cancel outdated runs)
- Scheduled workflows (new trigger should cancel old run)

**cancel-in-progress: false** for:

- Issue-based workflows (avoid race conditions)
- Critical deployment workflows (preserve all runs)

**Savings**: ~30% reduction in workflow minutes = $400/year

## Cost Monitoring

### Monthly Review Checklist

1. **Review billing dashboard**: Check current month's metered usage
2. **Analyze top consumers**: Identify workflows with highest costs
3. **Validate optimizations**: Ensure path filters and concurrency groups are effective
4. **Investigate anomalies**: Flag unexpected cost spikes
5. **Update projections**: Forecast end-of-month costs

### Cost Alerts

Set up GitHub billing alerts at:

- **$50**: Warning threshold (50% of budget)
- **$80**: Action required (80% of budget)
- **$100**: Budget exceeded (emergency review)

### Metrics to Track

| Metric | Target | Actual | Status |
|--------|--------|--------|--------|
| Monthly workflow minutes | <10,000 | TBD | Monitor |
| Monthly artifact storage (GB-days) | <50 | TBD | Monitor |
| Cost per workflow run | <$0.01 | TBD | Monitor |
| False negative rate (path filters) | <1% | TBD | Monitor |

## Workflow Cost Analysis

### High-Cost Workflows

| Workflow | Est. Monthly Cost | Optimization Status |
|----------|------------------|---------------------|
| pester-tests | $20-30 | ✅ ARM (check-paths only), concurrency, path filter |

### Medium-Cost Workflows

| Workflow | Est. Monthly Cost | Optimization Status |
|----------|------------------|---------------------|
| ai-spec-validation | $8-12 | ✅ ARM, concurrency (no path filter; the job decides its own scope) |
| copilot-context-synthesis | $0 | Workflow deleted 2026-11-25 |
| validate-generated-agents | $5-10 | ⚠️ Windows (no ARM), concurrency, path filter |
| drift-detection | $3-5 | ✅ ARM, concurrency, path filter |

### Low-Cost Workflows

| Workflow | Est. Monthly Cost | Optimization Status |
|----------|------------------|---------------------|
| agent-metrics | $2-3 | ✅ ARM, concurrency, path filter |
| copilot-setup-steps | $1-2 | ✅ ARM, concurrency, path filter |
| label-pr | $1-2 | ✅ ARM, concurrency |
| validate-paths | $1-2 | ✅ ARM, concurrency |
| validate-planning-artifacts | $0 | Workflow deleted 2026-12-25 |

## Exception Process

### Requesting Exceptions

To request an exception to cost governance policies:

1. **Document justification**: Explain why exception is needed
2. **Quantify cost impact**: Estimate additional monthly cost
3. **Propose mitigation**: How to minimize cost increase
4. **Submit PR**: Update this document with exception details

### Approved Exceptions

| Exception | Justification | Cost Impact | Mitigation |
|-----------|---------------|-------------|------------|
| validate-generated-agents (Windows) | PowerShell generation requires Windows | +$5/mo | Path filter, concurrency control |
| pester-tests test job (Windows) | Pester tests require PowerShell on Windows | +$20/mo | Path filter, concurrency control |

## Emergency Cost Control

If monthly costs exceed $100:

1. **Immediate**: Disable non-critical scheduled workflows
2. **Short-term**: Increase path filter restrictiveness
3. **Medium-term**: Reduce scheduled workflow frequency
4. **Long-term**: Re-architect workflows for efficiency

### Non-Critical Workflows (Safe to Disable Temporarily)

- agent-metrics (weekly)
- drift-detection (weekly)
- copilot-context-synthesis (hourly sweep; deleted 2026-11-25)
- autoplan-route-eval (weekly; deleted 2026-11-25)

### Critical Workflows (Never Disable)

- pester-tests (blocks merge)
- validate-generated-agents (blocks merge)

### Advisory pull-request workflows

These workflows run on pull requests and stay advisory. The jobs that ran a model behind a provider environment (`agent-claude`, `agent-copilot`) were deleted on 2026-11-25 by owner decision. The four environments below gate no job now and can be deleted in GitHub settings (ADR-114). Checks from workflows listed as advisory never block merge unless the branch ruleset requires them (ADR-114 Decisions 5 and 7).

| Environment | Provider | Secrets |
|-------------|----------|---------|
| `agent-claude` | Claude | `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` |
| `agent-copilot` | Copilot | `COPILOT_GITHUB_TOKEN` |
| `agent-codex` | Codex | `OPENAI_API_KEY` |
| `agent-droid` | Droid | `FACTORY_API_KEY` |

All four still require a reviewer, but no job uses them. `agent-approval` is deleted (ADR-114 Decision 11 item 6).

- ai-spec-validation
- plugin-cli-smoke

No workflow reads a provider secret or runs in a provider environment now.

Do not add one for evals. Eval runs are subscription runs that agents start outside CI, and no eval credential or spend decision goes to the owner. The rule is in [evals/README.md](../evals/README.md#eval-runs-are-subscription-runs).

plugin-cli-smoke runs on pull requests, only when a change touches a smoke path (`scripts/validation/cli_smoke_paths.py`). Its Codex, Pi, and Claude hook discovery legs read no credential and run in no environment. plugin-cli-smoke stays advisory (owner decision 2026-11-05, ADR-114).

### Claude Max Monthly API Credits

Eval runs do not use these credits, because they do not use an API key.

Bottom line: the Claude calls that use `ANTHROPIC_API_KEY` can be paid from the monthly API credits included with a Claude Max plan, but only when that key was created in the Claude Console organization linked to the plan. The Claude Code runs that use `CLAUDE_CODE_OAUTH_TOKEN` count as Claude subscription usage and never draw on these credits.

What Anthropic documents:

- Max 5x includes $100 of API credits each month, and Max 20x includes $200. ([Help Center][max-credits-help], [Claude docs][max-credits-docs])
- You claim the credits once on claude.ai. Go to Settings > Billing, select "Link organization" in the API credits section, and choose the Console organization that should receive them. A plan links to one Console organization, and you can't change that link yourself. ([Help Center][max-credits-help])
- The credits refresh each billing cycle. Unused credits expire at the end of the cycle and don't roll over. ([Help Center][max-credits-help], [Claude docs][max-credits-docs])
- The credits cover the Claude API (the Messages API and the Message Batches API), the Console Playground, Claude Managed Agents, and the Claude Agent SDK. Everyone with an API key in the linked organization draws from the same balance. ([Help Center][max-credits-help], [Claude docs][max-credits-docs])
- The credits don't cover Claude Code. The Help Center excludes interactive Claude Code in the terminal, IDE, desktop, or web, and the Claude docs list Claude Code as not covered. ([Help Center][max-credits-help], [Claude docs][max-credits-docs])
- Monthly credits are spent before purchased credits. When they run out, requests continue only if the organization has purchased credits or auto-reload. Otherwise API requests stop until the next monthly credits arrive, and the usage is never charged to the Claude plan. ([Help Center][max-credits-help], [Claude docs][max-credits-docs])
- The Console Billing page shows each credit with its amount and expiry date. ([Help Center][max-credits-help])
- A token made with `claude setup-token` and set as `CLAUDE_CODE_OAUTH_TOKEN` authenticates with your Claude subscription. ([Claude Code authentication][claude-code-auth])

How the `agent-claude` secrets map to the credits:

| Secret | How the repo uses it | Draws on the monthly API credits |
|--------|----------------------|----------------------------------|
| `ANTHROPIC_API_KEY` | Calls the Messages API directly, through the `anthropic` SDK in `.github/actions/ai-review` or the HTTP client in `scripts/eval/_anthropic_api.py`. Was used by ai-spec-review, pr-maintenance, artifact-insight-scanner, ai-metrics-analysis, autoplan-route-eval, skill-overlap-eval, slash-command-quality, and software-engineering-library-activation. Those workflows, or their model jobs, were deleted on 2026-11-25, so no workflow reads it now. | Yes, when the key was created in the linked Console organization. |
| `CLAUDE_CODE_OAUTH_TOKEN` | Ran Claude Code through `anthropics/claude-code-action` in claude and post-pr-retrospective, which were deleted on 2026-11-25, and through the Claude Code CLI in the plugin-cli-smoke leg that was also deleted. No workflow reads it now. | No. The token uses the Claude subscription. |

[max-credits-help]: https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-and-team-plans
[max-credits-docs]: https://docs.claude.com/en/docs/about-claude/api-credits-for-subscribers
[claude-code-auth]: https://docs.anthropic.com/en/docs/claude-code/authentication

## Best Practices

### Workflow Design

1. **Use dorny/paths-filter** for complex path logic instead of top-level path filters
2. **Implement early exit** for skip conditions to minimize billable minutes
3. **Cache dependencies** (npm, pip, etc.) to reduce installation time
4. **Run fast checks first** (linting, formatting) before expensive tests
5. **Use matrix builds judiciously** (each matrix leg multiplies cost)

### Runner Usage

1. **Prefer ARM runners** unless x64-specific dependencies
2. **Use ubuntu-24.04-arm** (not ubuntu-latest) for explicit ARM
3. **Avoid ubuntu-latest** (x64) unless documented exception
4. **Use smallest runner** for the job (standard, not large)

### Artifact Management

1. **Delete artifacts programmatically** when no longer needed
2. **Use job outputs** for small data instead of artifacts
3. **Compress large artifacts** before upload
4. **Avoid uploading build artifacts** (use caching instead)

## Review Schedule

- **Weekly**: Review high-cost workflows for anomalies
- **Monthly**: Full cost review and optimization opportunities
- **Quarterly**: Revisit cost governance policies and targets

## References

- ADR-014: GitHub Actions ARM Runner Migration
- ADR-015: Artifact Storage Minimization Strategy
- ADR-016: Workflow Execution Optimization Strategy
- [GitHub Pricing: Actions](https://docs.github.com/en/billing/managing-billing-for-github-actions/about-billing-for-github-actions)
- [GitHub Actions: Usage limits](https://docs.github.com/en/actions/learn-github-actions/usage-limits-billing-and-administration)

---

**Last Updated**: 2026-10-24
**Next Review**: 2026-11-24
**Owner**: DevOps Team
