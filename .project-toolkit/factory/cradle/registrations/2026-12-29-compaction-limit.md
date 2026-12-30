# Registration: when should a long session compact?

Registered before the first graded run, for the closing measurement of issue #8209. Do not
change this file after a graded run. A change needs a new registration and new runs.

## Question

What does one accepted issue cost when a `claude-opus-5-6` worker at high effort works
through a queue in one session, for each limit at which the session compacts?

## Suite

`queue-8209-eight-fixes`: eight closed issues at the base `019abf42e` (2026-10-18), with
unchanged issue texts and 52 tests from the real fixes. A run gives 0 to 8 accepted issues.
The tests of #7217 cover two of its five defects, so its grade is weaker than the others.

## Arms

| Arm | `CLAUDE_CODE_AUTO_COMPACT_WINDOW` | Why |
| --- | --- | --- |
| `window-300k` | 300000 | The live setting. A pilot on this suite compacted once, at 261924 tokens |
| `window-300k-again` | 300000 | The same setting. The difference between these two is noise |
| `window-200k` | 200000 | Compacts earlier. In a pilot it compacted 4 times and did not thrash |
| `window-1000k` | 1000000 | A pilot on this suite reached 362139 tokens and did not compact |

A window of 120000 is no arm: a pilot stopped with "Autocompact is thrashing" (2026-12-29).

## Runs

- 12 runs of each arm, 48 in all, in 12 blocks. A block has one run of each arm, and the runs
  start in the order of [the schedule](2026-12-29-compaction-limit.json). Each arm has each
  place in a block three times. The `attempt` of a run is its block.
- Why 12: the three pilots at 300000 on queues of eight and ten issues cost 1.55, 0.88 and
  1.36 USD for each accepted issue (2026-12-29). The standard deviation of the logarithm is
  0.30, and three pilots do not fix it well, so the plan uses 0.4. A simulation with a
  spread of 0.4 and one candidate arm, without the condition on accepted issues, finds a
  true ratio of 0.5 in 92% of the experiments and 0.65 in 52%. With 8 runs it finds them in
  73% and 31%. With no true difference it names a wrong winner or loser in about 1%, and it
  gives no verdict in 5%.
- Each run has the same limits: 200 USD, 21600 seconds, 4000 calls. The schedule names the
  commit of the runner, the scenario, and the brief. Every run uses one private copy of
  Claude Code 2.1.358, so an update of the host does not reach the experiment.
- At most two runs of this schedule go at the same time, and they start only when the CPU
  `some avg60` is below 25. When it stays above that for 10 minutes and no run of the
  schedule is active, one run starts. The fidelity runs may go beside them.
- No grade is made before the last run ends. Pilots do not count.

## Measure

- Primary: USD for each accepted issue. Secondary: fresh tokens for each accepted issue
  (input, output, and cache writes, from the log on the host).
- The value of an arm is the spend of its 12 runs divided by the accepted issues of its 12
  runs, the same number that `compare-arms` prints as `per_accepted`.
- The ratio of an arm compares it with the two 300k arms together. Its 95% interval comes
  from a jackknife over the 12 blocks, with `t(0.975, 11)` from `_skillopt_trust.py`.
- Noise floor: the half width of that interval, as a logarithm, for `window-300k-again`
  against `window-300k`. When the interval does not hold a ratio of 1, the instrument failed
  and no arm gets a verdict.
- When Claude Code reports no USD for a run, the value is computed from the log on the host:
  4 USD for a million input tokens, 20 for output, 0.2 for cache reads, and 5 for cache
  writes. These rates give the reported USD of all 9 pilots exactly (2026-12-29).

## Pass rule, for each of the two measures

| Verdict | Condition |
| --- | --- |
| Cheaper | Ratio at most 0.80, the whole interval below 1, the difference above the noise floor, and the mean of accepted issues for each run not more than 0.5 below that of the 300k arms |
| Costs more | Ratio at least 1.25, the whole interval above 1, and the difference above the noise floor |
| Comparable | The whole interval lies from 0.80 to 1.25 |
| No difference shown | Everything else |

An arm wins only when it is cheaper on the primary measure. 0.80 and 1.25 are the cost
ratios of the improvement loop's decision rule. There are two comparisons, and the interval
has no correction for that. This program is the rule. Where the text above differs, the
program decides:

```python
"""Print the verdict of each arm. usage: python rule.py SCHEDULE.json RUNS.json

RUNS.json maps each run name of the schedule to {"accepted", "usd", "fresh"}. A replaced run
has the name of the run that it replaces. A run that did not complete has 0 accepted issues.
"""

import json
import math
import sys

sys.path.insert(0, "src/claude/skills/skillopt/scripts")
from _skillopt_trust import t_critical

LIVE, AGAIN = "window-300k", "window-300k-again"


def once(pairs):
    assert len(dict(pairs)) == len(pairs), "a name is there twice"
    return dict(pairs)


plan, runs = (json.load(open(p, encoding="utf-8"), object_pairs_hook=once) for p in sys.argv[1:])
cells = {(run["attempt"], run["arm"]): runs.pop(run["name"]) for run in plan["runs"]}
assert not runs, f"not in the schedule: {sorted(runs)}"
blocks, arms = ({key[i] for key in cells} for i in (0, 1))
assert len(blocks) == 12 and len(arms) == 4 and len(cells) == 48


def compare(measure, arm, controls):
    """The log of the cost ratio, and the half width of its 95% interval (jackknife)."""

    def price(names, left_out):
        kept = [cells[b, name] for b in blocks if b != left_out for name in names]
        return sum(run[measure] for run in kept) / sum(run["accepted"] for run in kept)

    def ratio(left_out=None):
        return math.log(price([arm], left_out) / price(controls, left_out))

    parts = [ratio(b) for b in blocks]
    mean, n = sum(parts) / len(parts), len(parts)
    error = math.sqrt((n - 1) / n * sum((part - mean) ** 2 for part in parts))
    return ratio(), t_critical(n - 1) * error


def accepted(names):
    return sum(cells[b, name]["accepted"] for b in blocks for name in names) / 12 / len(names)


def has_price(name):
    """An arm needs an accepted issue in two blocks, or no block can be left out."""
    return sum(cells[b, name]["accepted"] > 0 for b in blocks) >= 2


for measure in ("usd", "fresh"):
    if not (has_price(LIVE) and has_price(AGAIN)):
        print(f"{measure}: the live setting has no price, no verdict")
        continue
    noise, floor = compare(measure, AGAIN, [LIVE])
    works = abs(noise) <= floor
    print(f"{measure}: {AGAIN} ratio {math.exp(noise):.3f}, floor {floor:.3f}, works: {works}")
    for arm in sorted(arms - {LIVE, AGAIN}):
        if not has_price(arm):
            print(f"  {arm}: no price, {'costs more' if works else 'no verdict'}")
            continue
        log, half = compare(measure, arm, [LIVE, AGAIN])
        value, low, high = (math.exp(x) for x in (log, log - half, log + half))
        as_good = accepted([arm]) >= accepted([LIVE, AGAIN]) - 0.5
        if not works:
            verdict = "no verdict"
        elif value <= 0.80 and high < 1 and -log > floor and as_good:
            verdict = "cheaper"
        elif value >= 1.25 and low > 1 and log > floor:
            verdict = "costs more"
        elif low >= 0.80 and high <= 1.25:
            verdict = "comparable"
        else:
            verdict = "no difference shown"
        print(f"  {arm}: ratio {value:.3f} [{low:.3f}, {high:.3f}], as good: {as_good}, {verdict}")
```

## Runs that fail

- A run that thrashes, reaches a limit, or stops by itself counts against its arm, with its
  spend and with 0 accepted issues.
- A replacement is allowed only when the host or the gateway broke the run: no record, a lost
  sandbox, a full disk, a gateway that gave no answer, or a usage limit that ended the run. The
  replacement runs at the end of the schedule with attempt number 12 plus its place among the
  replacements. In the calculation it takes the cell of the first run. The first record stays
  and is reported.
- An arm with accepted issues in fewer than two blocks has no value, and its verdict is
  "costs more". When that happens to a 300k arm, no arm gets a verdict.
- A run in which a second model answered counts, and the report names it.
- After 6 replacements the experiment stops, and the report says so.
- When the provider refuses a call for a usage limit, no new run starts until the reset.
- When the private copy of the harness is lost, the experiment stops.

## Also reported, with no pass rule

- Every run: spend, accepted issues, compactions, peak context, time, and CPU pressure at
  the start.
- The cost of cache writes that repeat a context the cache lost. In a pilot, long waits on a
  busy host caused seven such writes of 118510 to 253662 tokens. They make a large context
  cost more, so the result depends on how long a worker waits between calls.

## What this cannot show

It holds for one suite, one model, one effort, and one busy host. It does not show the
effect on work that needs facts from early in the session, because the eight issues are
independent.

The rule seldom says "comparable". In a simulation with no true difference it does so in 8% of
the experiments with a spread of 0.3 and in 1% with 0.4. "No difference shown" is then the
usual verdict, and it does not mean that the arms are equal.

The 300k pilot on this suite compacted once. A 300k run that does not compact is the same
treatment as a 1000k run, so the report gives the compactions of each run.
