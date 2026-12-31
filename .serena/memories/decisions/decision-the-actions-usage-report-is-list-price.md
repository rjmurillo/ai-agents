# decision-the-actions-usage-report-is-list-price

- **Question**: The metered usage report gives this repository a large dollar figure (about $3,900 for December 2026, read on 2026-12-30). Does a cut in workflow minutes here save that money?
- **Conventional answer**: Yes. `docs/COST-GOVERNANCE.md` and ADR-025 treat usage in this repository as money owed, with a target of $100 a month.
- **First-principles position**: No. The report is list price. GitHub does not charge for standard runners in a public repository, so the figure is not on an invoice.
- **Evidence**:
  - [2026-12-30] [ext:docs.github.com/en/billing/concepts/product-billing/github-actions]: Standard runners in public repositories are free.
  - [2026-12-30] [ext:usage-report]: A list-price model of the jobs from 12-28 and 12-29 came within 3% of the report for those two days. The model takes each job from the Actions jobs API, rounds it up to a whole minute, and multiplies by the list price of its runner.
  - [2026-12-30] [ext:github-api]: Each job rounds up to a whole minute, so many small jobs raise the figure more than the work does.
  - Limit: the net invoice was not read.
- **Decision**: Judge a workflow change here by wait time and queue length, not by dollars. `workflow-failure-alert.yml` got a `main` branch filter for that reason: 667 runs in two days (12-28 and 12-29) were nearly all for pull requests, which its script rejects. A 10x cut of the list price is not possible while ADR-101 and issue #6239 keep the full test run on each pull request; the estimate was about 2x.

## Relations

- **related_to**: [cost-summary-reference](../cost/cost-summary-reference.md)
- **related_to**: [decision-models-already-pass-most-ci-cost-behaviors-only-the-main-concurrency-key-fails](decision-models-already-pass-most-ci-cost-behaviors-only-the-main-concurrency-key-fails.md)
