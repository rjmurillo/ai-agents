# Cost units

The one list of cost units is `judge_format.cost_units` in the improvement loop's
[blueprint](../../factory/improvement-loop/blueprint.yaml). The loop cannot count any
other unit, so `scripts.friction_judge` refuses a finding that has one. The command
exits 1 and names the finding and the unit. A `findings.json` from before a unit left
the list is refused the same way: run `scan` again in a new run directory.

An issue filed by hand through the `friction` skill has its own gate. It refuses a
measured cost with no unit from this list. A line with another unit can stand beside
the listed one. The gate reads `COST_UNITS` in the skill's `friction_schema.py`, and a
test compares that set with the blueprint.

## Scorer findings

A scorer counts waste events. An event count is a cost only when each event is an
attempt: work done again, or a call that failed. The loop prices an attempt as a retry.
The unit follows the verdict's waste source:

| Waste source | One event is | Unit filed | Cost part |
|---|---|---|---|
| `rework` | work done again because the first attempt was wrong | `rework_events` | retries |
| `iteration_cycles` | one more pass of the same loop | `iteration_cycles_events` | retries |
| `failed_tool_calls` | a failed call or its retry | `failed_tool_calls_events` | retries |
| `flailing` | an unchanged retry, a poll, a sleep, or a guess | `session_tokens` | tokens |
| `stage_overhead` | work that another stage already did | `session_tokens` | tokens |
| `information_gathering` | a repeated or oversized read | `session_tokens` | tokens |
| `cost_to_human` | a human message that steers or corrects | `session_tokens` | tokens |

- An incident whose sessions name both `rework` and `iteration_cycles` files their sum as
  `retries`. Any other mix files `session_tokens`. That includes a mix with
  `failed_tool_calls`, because a failed call that nobody repeats is not a retry.
- `session_tokens` is the fresh tokens (input, output, and cache write) of the sessions
  that show the waste, subagents included, inside the transcript window. History that a
  resumed session repeats counts in its source session only, and the scorer reads it there
  only. The number covers all the
  work of those sessions, so it is an upper bound on the waste, and the abort rule does
  not count it as measured friction.
- A session with no measured tokens in the window is left out of the sample, and no
  other session takes its place.
- The event count stays in the `waste_events` evidence line.

An issue filed before this page existed can show `session_tokens` that leave out the
subagents, include work outside the window, count the history that a resumed session
repeats, or read 0 for an unmeasured session.
