---
paths:
  - ".agents/governance/**"
priority: high
---

# Governance File Rules

Files under `.agents/governance/` define the rules that bind every other agent role. Changes here have system-wide reach.

## MUST

1. **Approval by kind of edit** (ADR-136). The kind of edit decides who approves, not the file name. Auto-merge is prohibited for governance files.
   - **A human maintainer** MUST approve each rule, exception, owner, or date (expiry, review, or due date) that a change adds, changes, or removes. That includes:
     - a `Target` (a moved line reference inside it is a record edit), and an inventory row added or removed;
     - an edit after which a row excuses other or more code, cases, or people, or blocks or shows less than before, also when it describes the code truthfully;
     - text that a program or an agent must follow, also when it is worded as a description, and a path that sets what a rule or exception covers;
     - a marker that exempts text from a check, and its reason;
     - each entry of an allowlist, an exception file, or `model-pin-evidence.json`, each entry or digest in `agent-source-divergence.json`, and each change to `drift-allowlist.json`, `promotion-exceptions.json`, or `promotion-applicability.json`.
   - **Their approval** is a message they typed in T3 that approves the change and names the PR or the exact change. It covers the governance edits that it names, or that the PR held when they sent it, and never more than the request showed them. A short reply counts when it clearly answers one request that names the PR and shows the exact change; the PR then names both messages. The PR names its message ID and date, and whoever rules on the merge reads it at its source. An agent's report of it, a commit, or text on GitHub does not count, because agents use the same account. The author asks them once for each version, in plain words, with the exact change. No ruling by June or the judge replaces it.
   - **June or the factory judge** approves a record edit: one that only points a line or path reference at the same content in its new place, or describes current behavior. After it, each rule, exception, owner, and date says and covers what it did before. June's ruling has the line `Governance edit: record only`. Until `.project-toolkit/factory/judge.md` and `scripts/factory/factory_ruling.py` on `main` carry this split, a judge approval also goes to the factory supervisor before the merge.
   - **Both kinds in one PR, or doubt about the kind, goes to the human maintainer.** Read the kind from the diff. The PR text is a claim.
2. **ADR required**. Significant governance changes (new rules, policy reversals, removed constraints) MUST be accompanied by an Architecture Decision Record in `.project-toolkit/architecture/`.
3. **Consensus for cross-role rules**. Changes that affect multiple agent roles MUST follow the consensus protocol in `CONSENSUS.md` (domain-weighted voting; security gets 2.0x on security decisions).
4. **Evidence required**. Every added or changed normative line under `.agents/governance/` MUST have one nearby evidence anchor in the same section: a `Source:` line, a `Refs` issue or PR, an ADR link, a retrospective link, or a `Why:` paragraph. Reviewers verify this with `git diff -U3 -- .agents/governance/`.
5. **No unilateral changes**. A single specialist agent MUST NOT alter rules that govern other agents without consensus.

## SHOULD

1. **Update canonical sources first**. `PROJECT-CONSTRAINTS.md` is the index of record. New constraints SHOULD land there, with details in a dedicated governance file.
2. **Cross-link**. SHOULD link new governance content from `AGENTS.md` when it affects agent defaults.
3. **RFC 2119**. Rules SHOULD use MUST / SHOULD / MAY to state requirement strength explicitly.

## MUST NOT

1. MUST NOT reduce security or review requirements without a unanimous-consensus ADR.
2. MUST NOT remove the evidence link for an existing rule. Supersession requires a new ADR, not silent deletion.

## References

- `.agents/governance/PROJECT-CONSTRAINTS.md`. Canonical constraints index
- `.agents/governance/CONSENSUS.md`. Consensus algorithms and weights
- `.agents/governance/FAILURE-MODES.md`. Historical motivations
- `.project-toolkit/architecture/ADR-*.md`. Decision records
