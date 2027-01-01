# Worker effort test

**Question:** does Opus 5.6 at `medium` effort merge default worker tasks as well as at `high`,
for less money? [FRONTIER.md](FRONTIER.md) cannot answer it, because nobody assigned that work at
random.

Richard asked for the test on 2027-01-01. [worker-effort-test.yaml](worker-effort-test.yaml) holds
its definition. [The dispatcher page](../dispatcher/dispatcher.md#worker-effort-test) tells a
launcher what to do.

## Design

| Part | Choice |
| --- | --- |
| Arms | `high` (control, the current route) and `medium` (treatment), at the same time |
| Tasks | Default workers only. Harder tasks and quota routes stay out, each with its reason |
| Unit | One lane: a T3 thread that an agent launched as a worker |
| Assignment | A hash of the lane title. It reads no size, no repository and no earlier lane |
| Record | One line in the launch brief. T3 keeps the first message of a thread unchanged |
| Outcome | Merged PRs of decided PRs, and list-price USD per merged PR |

- **A lane keeps its arm.** When its effort changes later, it still counts for the arm that it
  started in. The report shows how many lanes changed.
- **One PR, one lane.** The lane that made a PR gets it, else the lane that linked it first. Two
  lanes of different arms can then share a PR, and both stay in the test.
- **The arm sets the lead thread only.** Its child agents keep their own levels. Their spend counts
  when they share the session of the lane.

## Read the result

Run these on the computer that holds the T3 database. `<db>` is `~/.t3/userdata/statev2.sqlite`, and
`<id>` is the project ID in T3.

1. Print the hub query. Its output has private session IDs, so do not commit or post it:

   ```sh
   uv run --frozen python -m scripts.factory.effort_test query --database <db> --project <id>
   ```

2. Run that `query` with its `params` through the `run_query` tool of the hub log. Save the answer in
   a private file.
3. Print the report. It holds counts only. Without `--usage` the spend is `unknown`:

   ```sh
   uv run --frozen python -m scripts.factory.effort_test report --database <db> --project <id> \
     --usage <file>
   ```

## When it ends

The first line of the report says which case holds:

| Line | Meaning | Action |
| --- | --- | --- |
| `COLLECTING` | An arm has fewer than 30 decided PRs or 10 deliveries | Go on |
| `STOP` | `medium` has 10 or more decided PRs and merged under 80% of them | Set `status: stopped` in a PR |
| `READY` | Both arms have a large sample | Give Richard the report and ask for a ruling |

No result changes the `worker` route by itself. To end the test, set `status: stopped`. Each new
worker then takes its class pick, and the report still works.

## Limits

- The report reads one T3 database. Lanes on another computer need a report there.
- PR states come from T3. They can be some minutes old.
- Spend leaves out advisor calls and Codex child runs, because the hub log does not tie them to the
  session of a lane. Both arms have the same gap. The low and the high price are the two cache-write
  lifetimes.
- A merge is the only quality signal. When both arms merge everything, the test ranks cost only.
- Lanes that started with no PR are in `Lanes` and in the spend, but not in the merge rate. Compare
  `Lanes` with `Deliveries` before you trust the rate.
