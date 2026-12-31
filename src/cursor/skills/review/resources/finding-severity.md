# Finding severity, finding kind, and the Not run section

Three parts of the rendered review. All are display only: they never feed `merge_verdicts`, and they never change a flagged note or a frozen finding.

## Severity (issue #7351)

Each finding keeps the severity its axis recorded. The axis verdict is a separate result: it comes from the highest finding (`critical` gives `CRITICAL_FAIL`, `high` gives `WARN`), and a label never flows back the other way. A `WARN` axis holding one `high` and one `low` finding renders IMPORTANT and SUGGESTION. A `CRITICAL_FAIL` axis holding one `critical` and one `low` renders CRITICAL and SUGGESTION.

### Mapping

Match the finding's own value case-insensitively.

| Finding value | Severity |
|---|---|
| `critical`, `blocking` | CRITICAL |
| `high`, `non-blocking` | IMPORTANT |
| `medium`, `low`, `polish` | SUGGESTION |
| absent or any other value | UNSPECIFIED |

Axes record `critical|high|medium|low`. The `qa` table also uses `BLOCKING`. Step 4c records a disposition (`blocking`, `non-blocking`, `polish`) and no severity, so its dispositions map as shown.

### Local scanner values

The `golden-principles` and `taste-lints` scanners (local axes 3 and 4) print a `severity` on each item of the JSON `violations` array. Their values are `error` and `warning`. Map them by their effect on the axis verdict: `adapt_local_axis_verdict` turns a positive `error_count` into `FAIL`, which `merge_verdicts` turns into `CRITICAL_FAIL`, and it turns a positive `warning_count` with no errors into `WARN`.

| Scanner value | Severity |
|---|---|
| `error` | CRITICAL |
| `warning` | IMPORTANT |

### Doc-accuracy values

`doc-accuracy` (local axis 2) prints a `severity` of `critical`, `high`, `medium`, `low`, or `info` on each finding. The axis is a gate, and the review runs it without `--severity-threshold`, so the default `high` applies. A finding at or above `gate_result.threshold` turns the gate to `FAIL` (exit 10), which `adapt_local_axis_verdict` reports as `FAIL` and `merge_verdicts` turns into `CRITICAL_FAIL`. Label such a finding CRITICAL, so at the default threshold `critical` and `high` render CRITICAL, not the IMPORTANT the table gives `high` on other axes. A finding below the threshold cannot move the verdict, so it follows the table: `medium` and `low` render SUGGESTION. `info` marks a finding outside the diff, which never blocks, and renders UNSPECIFIED.

### Rules

- Print the finding's own value after the label, as `IMPORTANT (high)`, so `medium` and `low` stay distinguishable inside SUGGESTION.
- A finding with no value, or a value outside the table, is UNSPECIFIED. Print the raw value when there is one. Never take the severity from the axis verdict or from a sibling finding.
- A label never claims more than its value can do to the axis verdict. `critical`, `blocking`, scanner `error`, and a `doc-accuracy` finding at or above the gate threshold can fail the axis. `high`, `non-blocking`, and scanner `warning` can make it `WARN`. `medium`, `low`, and `polish` cannot move it, so they are SUGGESTION.
- The label is display only. It never feeds `merge_verdicts`, never changes step 6 or step 7, and never touches the blocking-security, `UNKNOWN`, flagged-note, or round-cap rules.
- An axis can hold findings of any label under any verdict. A `CRITICAL_FAIL` axis may list no `critical` finding (a failure trigger, a Stage-1 short-circuit), and a `WARN` axis may list no `high` one (summary context, the 4a downgrade). Report both as recorded.
- A local axis with a section above takes its labels from that section, which overrides the value table. A local axis with no section above (`code-qualities-assessment`) reports scores and an exit code, not a per-item value, so its findings are UNSPECIFIED.
- Adding, removing, or reordering findings changes no other finding's label.

## Kind

Every CRITICAL and IMPORTANT finding carries a **kind**: two to four plain words that name the mistake, not the line. A SUGGESTION may carry one.

The orchestrator assigns the kind when it writes the report, so an axis adds no field to its JSON. A kind is narrower than `category`: `error-handling` is a category, `swallowed error` is a kind.

1. Use the table's words when the mistake is in the table. Do not write a near-synonym.
2. When it is not in the table, reuse the kind an earlier report in this session, or one the caller gives you, used for the same mistake.
3. Coin a new kind only after both. Use lower case. Name no file, function, or axis. After the findings, print `New kind: <kind>: <the mistake>` for each one. The table is the only lasting list, so a maintainer adds the row when the mistake recurs. The marker commit holds verdicts, not kinds.
4. The same mistake gets the same words every time: across findings, axes, and rounds. Print the kind on each finding, not once for a group, so a search can count repeats.

| Kind | The mistake |
|---|---|
| `swallowed error` | A failure is caught and dropped, or returned as an empty result |
| `masked contract change` | A default or fallback hides a renamed, missing, or retyped upstream field |
| `missing soft-delete filter` | Deleted rows come back because a read lacks the filter |
| `lost transaction` | A path with several writes can now stop half done |
| `unscoped query` | A read or write misses its tenant, owner, or permission filter |
| `query per row` | A loop makes one query or call for each item |
| `blocking call` | Synchronous I/O where the codebase is async |
| `redundant work` | The same result is computed or fetched again |
| `wasteful allocation` | The code builds data that it does not need |
| `workaround comment` | A comment defends a workaround |
| `misleading comment` | A comment contradicts the code |
| `misleading name` | A name says something the code does not do |
| `duplicated rule` | One business rule has two owners |
| `unpinned guard` | A new guard can be broken and its test still passes |
| `missing test` | A new branch or error path has no test |
| `unchecked input` | Untrusted input reaches code with no check |

## Not run

Every report ends with this section, after the findings, on every verdict, PASS included:

```text
**Not run**
- <check>: <reason>
```

Give one line for each check that a reader could think ran. Group checks that share one reason.

- an axis that `select_axes.py` skipped, a short-circuit marked `SKIPPED`, or that ended `UNKNOWN`
- a guard break, test suite, or build that a reviewer could not start, or did not start
- a scanner or script with no result, such as CodeQL or the 4a scope check

Write `- none` when everything ran. Never write that a check passed, or was clean, when it did not run. This section explains a gap. It does not excuse one: an `UNKNOWN` axis still goes to `merge_verdicts`.
