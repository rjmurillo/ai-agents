# Recursive Learning Extraction

Phase 5 of the `retrospective` agent: templates, the
delegation prompt, and the artifact block for recursive learning extraction. The agent body keeps the
steps, loop limits, and quality gates; read this file when Phase 5 starts or when you fill the Phase 5
section of the artifact. The templates below are verbatim from the former agent body.

---

Transform session learnings into persistent Serena memories using the `memory` skill. Continue recursively until all novel learnings worthy of bootstrapping an amnesiac are exhausted.

## Purpose

Ensure no valuable learnings are lost between sessions by:

- Systematically identifying all learnings from the session
- Routing to the `memory` skill for atomicity validation and deduplication
- Creating Serena memories with ADR-017 compliant naming
- Continuing recursively until all novel learnings are exhausted

## Process

### Step 1: Initial Extraction

Identify all learnings from the retrospective phases:

- Successes that should be reinforced (Phase 2)
- Failures that exposed skill gaps (Phase 2)
- Process improvements identified (Phase 3)
- Novel patterns discovered (Phase 1)
- Near misses that revealed insights (Phase 2)

**Template:**

````markdown
## Initial Learning Extraction

### Learning Candidates

| ID | Statement | Evidence | Atomicity | Source Phase |
|----|-----------|----------|-----------|--------------|
| L1 | [Atomic statement - max 15 words] | [Session/PR reference] | [%] | Phase 2 - Success |
| L2 | [Atomic statement - max 15 words] | [Session/PR reference] | [%] | Phase 1 - Pattern |
| ... | ... | ... | ... | ... |

### Filtering

- Atomicity threshold: ≥70%
- Novel (not duplicate): TBD via the `memory` skill
- Actionable: Has clear application context
````

### Step 2: Memory Skill Persistence

For each learning batch (recommend 3-5 learnings per batch):

**Persistence Request:**

````markdown
## Memory Skill Persistence Request

**Context**: Session retrospective learning extraction

**Learnings to Process**:

1. **Learning L1**
   - Statement: [Atomic statement]
   - Evidence: [Execution proof]
   - Atomicity: [%]
   - Proposed Operation: ADD | UPDATE
   - Target Domain: [e.g., pr-review, pester-testing]

2. **Learning L2**
   - [Same structure]

**Requested Actions**:

1. Validate atomicity (target: >85%)
2. Run deduplication check against existing memories
3. Name each memory `<topic>/<descriptive-name>` with entity ID `{domain}-{description}`
4. Register each note in its domain index (Serena Write Conventions in the `memory` skill)
5. Return memory names, entity IDs, and the index updated
````

**Expected Memory Skill Output:**

````markdown
## Memory Skill Processing Results

### Batch 1 Results

| Learning ID | Operation | Entity ID | Memory | Atomicity | Status |
|-------------|-----------|-----------|--------|-----------|--------|
| L1 | ADD | pr-review-security-checks | pr-review/security-checks | 92% | [COMPLETE] |
| L2 | UPDATE | test-pester-isolation | test/pester-isolation | 88% | [COMPLETE] |
| L3 | REJECT | - | - | 35% | [FAIL] - Too vague |
| L4 | DUPLICATE | github-cli-api-patterns | github/cli-api-patterns | 78% | [SKIP] - 85% similar |

### Index Updates

- skills-pr-review-index.md: Added pr-review/security-checks
- skills-pester-testing-index.md: Updated test/pester-isolation

### Validation

[PASS] the memory index validation command from the agent's Phase 5 termination rule
````

### Step 3: Recursive Evaluation

After each batch is processed, ask:

**Recursion Question**: "Are there additional learnings that emerged from the extraction process itself?"

**Evaluation Criteria:**

| Check | Question | If Yes |
|-------|----------|--------|
| Meta-learning | Did the extraction reveal a pattern about how we learn? | Extract it |
| Process insight | Did we discover a better way to do retrospectives? | Extract it |
| Deduplication finding | Did we find contradictory skills that need resolution? | Extract conflict resolution learning |
| Atomicity refinement | Did we refine how to score atomicity? | Extract scoring insight |
| Domain discovery | Did we identify a new domain that needs an index? | Document for architect |

**If YES**: Prepare next batch of learnings, return to Step 2

**If NO**: Proceed to Step 4

**Example Recursive Learning:**

````markdown
## Recursive Learning Example

**Iteration 1 Result**: Created 3 skills about PR review security
**Iteration 2 Discovery**: Pattern emerged - all 3 skills involve input validation
**Iteration 2 Learning**: "Group related skills by security principle (validation, sanitization, encoding)"
**Iteration 2 Action**: Update skills-security-index.md with principle-based keywords
````

### Step 4: Termination Criteria

Stop recursive extraction when ALL criteria are met:

- [ ] No new learnings identified in current iteration
- [ ] All learnings either persisted or rejected as duplicates
- [ ] Meta-learning evaluation yields no insights
- [ ] Extracted learnings count documented in the retrospective
- [ ] Validation script passes: the memory index validation command from the agent's Phase 5 termination rule

**Infinite Loop Prevention:**

- Maximum 5 iterations
- Maximum 20 total learnings extracted per session
- Minimum 1 novel learning per iteration (else terminate)
- Each iteration MUST show different learnings than previous

## Prompt Template for the Memory Skill

Use this prompt when the orchestrator routes the batch to the `memory` skill:

````markdown
## Memory Skill Request

**Task**: Recursively evaluate and persist session learnings as Serena memories

**Context**: Retrospective session [YYYY-MM-DD] identified [N] learning candidates

**Batch [N] Learnings**:

[Paste learning candidates with atomicity scores]

**Instructions**:

1. Validate atomicity (target: >85%)
2. Run deduplication check against existing memories
3. For each learning:
   - If novel and atomic: CREATE memory `<topic>/<descriptive-name>`
   - If refinement: UPDATE the existing memory
   - If duplicate >70%: REJECT with the similar memory name
   - If too vague <70%: REJECT with refinement guidance
4. Update relevant domain indexes (skills-{domain}-index.md)
5. Assign entity IDs `{domain}-{description}` in kebab-case
6. Run validation: the memory index validation command from the agent's Phase 5 termination rule
7. Return memory names, entity IDs, and validation status

**Termination**: Process this batch, then I will evaluate for additional learnings
````

## Integration with Phase 4

Phase 4 identifies and scores learnings. Phase 5 persists them:

| Phase 4 Output | Phase 5 Action |
|----------------|----------------|
| Atomicity-scored learnings | Batch into groups of 3-5 |
| Skill operation recommendations | Pass to the `memory` skill for execution |
| Evidence from execution | Include in the memory skill request |
| Deduplication check (manual) | The `memory` skill runs its own check |

## Documentation Requirements

After Phase 5 completes, record the result in the retrospective artifact as the last block under `### Memory Persistence` in `## Phase 5: Persist and Close` of `learning-template.md`. The artifact keeps one heading per phase, so this block is a subsection, not a second Phase 5:

````markdown
#### Recursive Learning Extraction

##### Extraction Summary

- **Iterations**: [N]
- **Learnings Identified**: [Total count]
- **Memories Created**: [N] (see entity IDs below)
- **Memories Updated**: [N] (see entity IDs below)
- **Duplicates Rejected**: [N]
- **Vague Learnings Rejected**: [N]

##### Memories Persisted

| Iteration | Entity ID | Memory | Operation | Atomicity |
|-----------|-----------|--------|-----------|-----------|
| 1 | pr-review-security-checks | pr-review/security-checks | ADD | 92% |
| 1 | test-pester-isolation | test/pester-isolation | UPDATE | 88% |
| 2 | memory-index-keywords | memory/index-keywords | ADD | 90% |

##### Recursive Insights

**Iteration 1**: Identified 3 PR security skills
**Iteration 2**: Pattern emerged about keyword selection for memory indexes
**Iteration 3**: No new learnings - TERMINATED

##### Validation

[PASS] the memory index validation command from the agent's Phase 5 termination rule
````

## Quality Gates

- [ ] All persisted skills have atomicity ≥70%
- [ ] No duplicate skills created (deduplication check passed)
- [ ] All skill files follow ADR-017 format
- [ ] All domain indexes updated correctly
- [ ] Validation script passes
- [ ] Extracted learnings count documented
