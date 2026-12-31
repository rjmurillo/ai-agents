# Instruction changes that evidence already settled

Read this when a ruling, a measured failure, or an audit says that an
instruction must change. The held-out gate answers "is this text better?". It
cannot answer "did the owner reverse the rule?" or "do two files still state
the old rule?". This path answers the second pair. The evidence decides that
the rule changes. `change_record.py check` decides that the change landed.

## Contents

- [Which path](#which-path)
- [Steps](#steps)
- [Types](#types)
- [Change record](#change-record)
- [Open items](#open-items)

## Which path

| What you have | Path |
|---|---|
| A wish to make the text better | The Process in SKILL.md, with the held-out gate |
| A ruling, a failure, a measured rate, or an audit, on record | This path |
| An opinion, or one correction with no record | Neither. Do not edit. Name the missing evidence |

This path never replaces an eval. When the edit changes a skill, agent file, or
prompt that has an eval set, run that set on the old and the new text for every
type, and record both results. Before the first run, write down how many more
runs a drop gets and how large a loss blocks the edit. When a case drops, run
it that often on both texts, side by side. A loss of that size does not land.
A `failure-rule` or `gate-threshold` edit to such a target also runs the
Process, because a new rule for the reader is a claim of better behavior.

## Steps

1. **Evidence.** Find the ruling, the failure, the rate, or the audit result
   on record. Note where it is, its date, and what it says. No record means no
   change.
2. **Type.** Pick one type below. If two fit, write two records. If none fits,
   do not force one. One such case is a ruling that adds a rule, replaces
   nothing, and moves no work between people. Do steps 3 to 6, run the check
   from step 3 again, and write `no type fits` with the evidence in the change
   description.
3. **Verifier.** Name a check that shows the problem now: an eval, a guard
   test, or a count. Run it on the old text and keep the result.
4. **Carriers.** List each place that states the rule: the source file, the
   documents, prompts and briefs, tests that pin the text, open branches, and
   live copies such as a scheduled job or a running agent's prompt. Search for
   the old words, not for the files you remember.
5. **Change.** Edit every carrier in one change. Edit the source, not a
   generated copy, then regenerate. Keep old text only where it is history,
   and date it there.
6. **Open work.** Read each open branch that touches a carrier. A branch
   written before the change can merge the old rule back. Tell its owner, and
   run the check again after it merges.
7. **Verify.** Run the check from step 3 again. Then run the record check on
   the final commit. Report `CHANGED_NOT_PROPAGATED` until it exits 0.

## Types

The inputs are the same for every type: the evidence, the carriers, the old words,
and a check that shows the problem now.

Each type needs evidence of the kind in the second column. The script refuses
a record without it.

| Type | Evidence kind | Change | Sweep | Verification |
|---|---|---|---|---|
| `ruling-reversal` | `ruling`: who decided, when, and which earlier ruling it replaces | State the new ruling and name the one it replaces | The old ruling's words in all files, open branches, and live copies | A guard test that fails on the old text |
| `superseded-route` | `ruling` or `audit`: the route, value, or name that is no longer current | Put the current value in the owner file. Point other files at it | Each line that states the old value as current | A test that compares the documents with the source of the value |
| `escalation-path` | `ruling` or `failure`: a request that went to a person who was not needed, or that nobody could close | Name who acts, on what surface, and how the request closes | Labels, templates, and briefs that send work to the old owner | A test of the new route. For a person's label, name the step only that person can do |
| `failure-rule` | `failure`: a count of the failure over a stated number of runs | The smallest rule that stops that failure | Texts that allow the old behavior | The same count on the new text, with the same runs and model |
| `gate-threshold` | `measurement`: pass rates per case, with run count and model | Move the limit, or replace the cases that no longer separate good text from bad | Each file that states the old limit or case count | The rates again. State whether the gate is now tighter or looser |
| `schema-drift` | `audit` or `failure`: a record that its reader cannot use, or a field no writer fills | Fix the writer and the reader together, and repair stored records | Other readers, writers, examples, and prompts that show the shape | A test that feeds a real stored record to the reader |

Rules that hold for two types:

- **`gate-threshold`.** Choose the new limit before you see how your own
  candidate scores on it. Never loosen a gate to let one change pass. Make the
  gate change on its own.
- **`escalation-path`.** Before you send a class of work to a person, ask
  which step only that person can do. If you cannot name one, the work stays
  with the agent or the reviewer that owns it.

## Change record

One JSON file holds the facts. Keep it in scratch space and paste it with the
check output into the change description.

```json
{
  "schema": "instruction-change/1",
  "type": "ruling-reversal",
  "rule": "The security reviewer runs before the style reviewer.",
  "evidence": [
    {"kind": "ruling", "ref": "issue 12, owner comment", "date": "2026-12-12",
     "result": "Security goes first. Replaces the ruling of 2026-12-01."}
  ],
  "carriers": [
    {"path": "AGENTS.md", "must_contain": "security reviewer runs before"}
  ],
  "retired": ["style reviewer runs first", "style review comes first"],
  "history": [{"path": "docs/rulings.md", "marker": "2026-12-01"}],
  "exclude": ["tests/fixtures"],
  "live_carriers": [
    {"name": "nightly review job", "readback": "2026-12-12: prompt line 4 has the new rule"}
  ],
  "verification": {
    "command": "pytest tests/test_review_order.py",
    "before": "2 failed, 1 passed",
    "after": "3 passed"
  }
}
```

- Every key is required. `retired`, `history`, `exclude`, and `live_carriers`
  can be empty lists. `retired` cannot be empty for `ruling-reversal` and
  `superseded-route`.
- `retired` and `must_contain` match without regard to case, line breaks,
  quotes, or Markdown marks. Write each wording that the search in step 4
  found. A phrase that is too short hits good text. A phrase that is too long
  misses a reworded copy. A whole number at the end of a phrase does not find a
  decimal: `limit is 0` does not find `limit is 0.45`, and `Python 3` does not
  find `Python 3.13`. List both when both are old. A comma ends a number, so
  `limit is 30` also finds `limit is 30,000`.
- A `retired` phrase cannot hold a Markdown link. A copy can have the same words
  with no link, or with another path. Write the words, the link target, or both
  as two phrases. The check does not see `[text][name]` as a link directly
  after a word, `)`, or `]`, because code has the same shape.
- A `history` marker needs a real date. It excuses a hit only when the marker
  is in the same paragraph, list item, or table row. In a file that is not
  prose, the marker must be on the same line.
- `exclude` takes folders or files, not patterns. Each hit there still prints
  as `EXCLUDED`, so a reviewer can see what you left out. It does not cover a
  link from another place. Exclude the link too when its text can stay.
- Commit first. The check reads the working tree, and `PROPAGATED` prints how
  many files have uncommitted changes. Only `0` describes the commit.
- The script never runs `verification.command`. You run it and record both
  results.

## Open items

Set `SKILLOPT_DIR` as SKILL.md shows, then run
`python3 "${SKILLOPT_DIR:?}/change_record.py" check --repo <repository root> --record <file>`.
It prints one line for each open item, then the status. Exit 0 is `PROPAGATED`. Exit 1 is
`CHANGED_NOT_PROPAGATED`. Exit 2 means that the record or the repository
cannot be read, and proves nothing.

| Item | Fix |
|---|---|
| `retired-text` | Change the line, or mark it as dated history |
| `carrier-missing`, `carrier-stale` | Edit the named file, or correct the record |
| `carrier-uncommitted` | Commit the file, and each link on the way to it. No link can pass through another link outside the repository. If git ignores it, name its tracked source. If an index flag hides its changes (`git ls-files -v`), clear the flag |
| `live-carrier-unread` | Read the live copy and record what it says |
| `verification-missing`, `verification-flat` | Run the check on the old and the new text. A check that does not move proves nothing |
| `unreadable` | The sweep did not read this file, link, or nested repository. Fix the access and run again, or check it yourself and name it in `exclude` |

The sweep finds the words you listed. It cannot find a copy that says the old
rule in other words, that a program joins from parts, or that a rare markup or
encoding splits. It does not read open branches. Steps 4 and 6 cover
those, and exit 0 does not prove them.
