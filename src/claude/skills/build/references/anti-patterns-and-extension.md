# Build anti-patterns and extension points

Read this when a slice is hard to test, when a review finding repeats one from
an earlier build, or when you add an exit gate, change the tier table, or build
on a stack without pytest. Section and phase names refer to this skill's
`SKILL.md`.

## Quality Signals

The agent should self-check:

- Is this hard to test? That indicates a design problem, not a test problem.
- Does every method read like a sentence? (Programming by Intention)
- Is coupling intentional or accidental?
- Would a stranger understand this code without asking questions?

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Writing code before a failing test | A test written after the code confirms the code's behavior, not the spec's contract | Write the test, watch it fail on the right assertion, then implement |
| Treating the exit gates as advisory | Produces the iteration paradox: reviewers flag what the implementer should have caught, and every revision costs more | Clear every in-scope finding in the same build cycle; apply "Gate failure disposition" to the rest |
| Shipping a detector without self-applying it | A guard that does not fire on conditions already in the branch has wrong logic, and nobody finds out until it matters | Run it against the branch before committing |
| Editing whatever file makes a failing validator pass | Might edit a generated mirror, a vendored file, or an unjustified baseline instead of the true owner | Run Phase 2b first; edit only the record's `permitted_change_location` |

## Extension Points

- **New exit gate.** Add it to the numbered list and to the Verification
  checkbox (in `completion-checklist-and-notes.md`) that covers the gates, so it is both run and checked.
- **Different tier calibration.** Phase 1's table maps tier to oversight. A
  project with different risk tolerance changes that table alone.
- **Non-pytest stacks.** Phase 3 step 3 names pytest because this project uses
  it. The unconditional-TDD rule is stack-independent; swap the runner.
