# Factory router gaps

Snapshot cutoff is 2026-12-19 08:28:20 UTC. A null spend or outcome means the
join lacks evidence. Zero in an aggregate means the query counted zero.

| Gap | Query and result | Smallest change |
| --- | --- | --- |
| June dispatcher attempt identities | **T1**, T3 run projection filtered to June, returned zero runs. **H1**, the June hub population, returned 308 Codex and 14,484 Copilot rows with zero live account markers. The supplied 7 merges and 21 credit-wave stalls have no join keys here. | In the dispatcher write one terminal receipt per attempt, including T3 thread and run IDs, issue, selected provider instance, model and effort, start/end, outcome, reason, and PR/head if any. Record credit-wave stops as provider failures. |
| Historical threads without app runs | **T1** found 5,379 runs in 325 threads. The T3 project has thousands of imported thread shells; the June shell query found one thread and zero app runs. | On historical import retain a run only when its native evidence identifies it. Keep the earlier dispatcher tally as aggregate evidence. |
| Worker and PR outcome attribution | **T2**, T3 explicit PR links, and **G1**, GitHub reads, returned 201 distinct links and 1 attributable terminal run outcome. Seven PRs on worker threads were merged with zero attributable worker runs. Eight plausible link-time joins lacked a structured exact-head merge receipt. Two of those eight had shell command output that could not bind the checkout to the PR head. Multi-run and shared PR links alone carry no producing run or SHA. **D1** returned zero dispatcher receipts. | The dispatcher contract now records a terminal attempt receipt with the T3 model selection and delivered PR head, as well as the run IDs it can confirm. Independently corroborate receipts before using them for model quality. |
| Non-PR outcomes, classes and stalls | **T1** and **T3** found 4,165 null outcomes, 4,943 `other` runs and no independently evidenced stalled runs. T3 completion, interruption and cancellation are transport states. | Set an explicit task class at dispatch and write a class-specific outcome. Use an accepted verdict for judge, an accepted artifact or cycle receipt for loop and orchestrator, and the executed check plus pass/fail for verify. Record a stall with its deadline and cause. The loop ledger now accepts `t3_run_id` as a caller-supplied reference for verifying the cycle outcome. |
| Effort defaults and substitutions | **T1** showed 1,106 missing selected efforts. **H4** found 516 covered runs whose observed hub model labels differ from the selection or include multiple labels. The model-by-effort table shows the missing slices. | Persist resolved provider/model/effort when launching and again after failover. Retain both requested and served identities. Record the explicit effort even for defaults. Keep default and experimental assignments comparable within a task class. |
| Missing native-window usage | **H2** found zero T3-shaped hub session IDs. **H4** matched 3,648 run windows by native session and time, with 1,484 runs having eligible windows but no live request and 247 having no eligible window. **T4** found no supported local run bridge for Grok and Muse. The query also requires a closed, nonoverlapping attempt and a supported provider mapping. | Use the shipped collector on the T3 host to capture new runs and native attempt windows. At the proxy boundary pass a controlled opaque run/attempt tag and persist it in request and error metadata, if proxy header propagation is supported. The deployed read schema exposes no such column. Verify ingestion against a tagged fixture before using it as a join key. |
| Billing and other provider failures | **T3** found four terminal billing failures and 1,064 other terminal provider/transport/usage-limit failures. **H5** exposes HTTP categories, with no structured billing marker in the view. HTTP 400 alone cannot identify a credit wave. | Persist a closed error reason (billing, quota, provider, transport, harness, task) on the attempt, from a provider classification, and carry that reason to proxy error metadata. Never persist a response body in the router. |
| Dollar cost for every route | **H3** found token/cache buckets, provider and model, with no USD or price basis in any hub request/usage view. Every route has zero priced outcomes. | Export actual metered charges with currency and billing basis where available. If using estimates, version the effective rate card by provider, served model, time, cache bucket and billing plan. Keep list-price estimates distinct from subscription charges. |
| Population coverage | **T1** is one ai-agents project on one T3 environment. **H2** is fleet-wide. Project or environment ownership cannot be inferred from traffic volume. | Repeat local capture per dispatch environment and retain an environment key alongside the app run and provider session receipts. |
| Provider quota headroom | **H6** observed 1,291 Sol high requests in the final hour before the wave. **Q1** confirmed the Codex meter schema. The local read returned a sign-in error, so the replay has zero observed quota windows. | Bind Hub accounts to authenticated provider meters. Sample each applicable window with a reset time and its used percentage. Use the shipped forecast and keep unstated windows unknown. |
| Harness model IDs | **T1** supplies the six existing T3 selections. **H7** found 9 requests for provisional model IDs from explicit Factory and Copilot clients at medium effort. **H10** verified 7 more task-class model identifiers across Devin, Factory and agy. Model catalogs do not establish the account binding or available headroom for a launch. | Capture the remaining catalog or launch receipts and verify native effort options and account bindings before activation. |

## Queries run

- **D1, dispatcher and class ledgers.** T3 `read_issue` on dispatcher
  [#8236](https://github.com/rjmurillo/ai-agents/issues/8236) returned one seed
  comment and zero finished entries. The judge ledger
  [#8196](https://github.com/rjmurillo/ai-agents/issues/8196) had 4 cycle records.
  The loop ledger [#8197](https://github.com/rjmurillo/ai-agents/issues/8197)
  had 3 cycle records. None of the 7 judge or loop cycles had a T3 run ID,
  and the T3 projection had no structured issue comment write from the
  judge or loop runs in the inspected interval starting December 18.
- **T5, later run receipts.** Repeated `RUNS`, `HEAD_EVIDENCE`, `ATTEMPTS`,
  and `H4` in the same project for runs requested from the snapshot cutoff
  through December 19 22:45 UTC. The capture found 348 rows including 222
  worker runs, 225 matched windows, and zero new exact-head merge receipts.
- **H6, live quota burn.** `BURN_QUERY` in
  [router_quota.py](../../../scripts/factory/router_quota.py) grouped live
  requests by provider, account, model and effort over
  `[2026-12-19 18:13:43Z, 2026-12-19 19:13:43Z)`. The day replay in
  [QUOTA.md](QUOTA.md) also counted status responses and traffic after the gap.
- **H7, harness proxy requests.** From November 20 to December 19 22:45 UTC,
  queried live non-error requests with the four provisional served model IDs
  and their observed spellings, grouped by normalized `user_agent`,
  `provider`, `requested_model`, `model` and `effort`. The
  `factory-cli` rows included 5 requests for Sol and 3 for Opus. The
  `copilot-agent-runtime` rows included 1 for Sol. Each row used medium effort.
- **H8, Neon proxy routes.** Over the H7 interval, grouped
  `hub.requests` by provider, requested model, served model and effort
  for `devin`, `antigravity`, and requested IDs starting with `devin/`.
  Counted HTTP 2xx without an error flag and HTTP 402/429. Some successful
  Neon responses carried generic client IDs. They verify a proxy route and
  leave the native harness mapping open.
- **H9, separate proxy errors.** Grouped `hub.errors` by provider,
  model, upstream status and client status from December 19 18:45 to
  22:45 UTC, then selected the three Codex error timestamps. The two
  Sol errors preceded its last request over 17 minutes later.
- **H10, native model catalogs.** `devin models --process-model in-process
  list` returned Opus and Fable IDs with a high-effort suffix.
  `agy models` returned `claude-opus-5-5-high`. `droid exec --help`
  advertised `claude-opus-5-5` as its model ID default. Each ID
  was confirmed for the model named in the task table.
- **Q1, provider meter contract.** Codex CLI 0.179.0
  `app-server generate-json-schema` exposed `account/rateLimits/read`,
  including `rateLimitsByLimitId`, `usedPercent` and `resetsAt`.
  A local `account/read` had no signed-in account and the meter read
  returned JSON-RPC `-32600` requiring sign-in. No exact account-level
  quota remaining amount or reset was recovered.
- **Q2, Antigravity meter.** `agy usage --json` returned active Gemini
  windows with `remaining_fraction` and `reset_time`. The additional
  third-party windows lacked reset times. The response contains no
  account identifier to join directly to the Hub results.

- **T1, T3 app runs and June coverage.** The exporter query `RUNS` in
  [router_capture.py](../../../scripts/factory/router_capture.py) reads
  `orchestration_v2_projection_runs` joined to
  `orchestration_v2_projection_threads` on `thread_id`. The project ID was
  `7060a95c-73e3-4abb-864a-2a55212cf633`. For June, the same join used
  `r.requested_at >= '2026-06-01' AND r.requested_at < '2026-07-01'`.
  An independent T3 thread list/read confirmed the project and run fields.
- **T2, T3 PR links.** Expand `json_each(t.payload_json, '$.pullRequests')`
  and select distinct `$.number` for host `github.com`, repository
  `rjmurillo/ai-agents`, and link time before the cutoff. The projection
  includes link time, source and cached terminal timestamps. `HEAD_EVIDENCE`
  captures the PR number and SHA from structured immediate merge results.
  `EARLIER_RUNS` retains timings for earlier-requested runs potentially active
  across the lower bound. It returned zero rows for this snapshot. PRs closed
  unmerged stay contextual until a worker receipt supplies a run and head.
- **T3, terminal error evidence.** `RUNS` selects the last T3 turn item of
  type `error` in each relevant run and retains a closed reason derived from
  `failure.class`, `failure.code`, or a credit-balance match. It emits no
  message text or other transcript content.
- **T4, native attempt windows.** `ATTEMPTS` reads the native ID and
  start/end fields on `orchestration_v2_projection_run_attempts`. The
  overlap check examines all local attempts that share the native ID. The
  proxy mappings in `ROUTES` cover the observed Codex, Claude and
  Antigravity provider instances.
- **G1, forge results.** T3 `pull_request_read` for each T2 number, with
  `repository=rjmurillo/ai-agents` and `include=["checks"]`, returned the
  head SHA, branch, state and head check rollup. Open PRs and thread links
  without a run attribution contribute zero PR outcomes.
- **H1, June hub population.** `hub.requests` filtered to
  `ts >= '2026-06-01' AND ts < '2026-07-01'`, grouped by provider, with
  `count()`, `countIf(session_id != '')`, and `countIf(account != '')`.
- **H2, live-window hub session shape.** `hub.requests` grouped by provider
  from November 15 to the cutoff. Counted nonempty session IDs and session
  IDs beginning with `mcp:`, `thread:`, or `run:thread:`. None used the
  T3 prefixes.
- **H3, hub schema.** Gateway query on `system.columns` with
  `database='hub'` for `requests`, `requests_meta`, `errors`, and
  `usage_daily`, ordered by table and position. The schema exposes native
  session IDs on request rows and status/file on the error view.
- **H4, hub window attribution.** Run the bounded `QUERY` from
  [router_hub.py](../../../scripts/factory/router_hub.py) for each batch of
  eligible T4 windows. All 33 batches returned successfully. The query
  matches native session ID, provider and attempt interval. It groups by
  window and returns only token buckets, request/file counts and hub labels.
  `SELECT timezone()` returned UTC. The exporter now explicitly uses UTC for
  both the outer batch bounds and the individual attempt windows.
- **H5, hub errors by status.** `hub.errors` filtered to the live window,
  grouped by `provider, status, client_status`, ordered by `count()`
  descending with a 40-row limit.

## Repeat collection

On the T3 host, use the repository root for these commands. Keep the three
source exports and the gateway parameters private. They contain native IDs
or branches. Use one T3 capture for both the gateway batch generation and
the final join, since batch indexes refer to that capture. The public report
uses stable SHA-256 identifiers for imported thread and run IDs that embed a
native session ID.

```sh
python3 -m scripts.factory.router_capture --database "$t3_db" \
  --project "$project_id" --since "$since_utc" --before "$cutoff_utc" > "$capture"
python3 -m scripts.factory.router_hub "$capture" > "$hub_calls"
# Run after verifying all source receipts below.
python3 -m scripts.factory.router_report "$capture" "$github" "$usage" > "${dataset}.next"
```

Between the second and third commands, send each JSONL entry in `$hub_calls`
to gateway `hub_logs_run_query`. Record success for each planned batch, then
collect the returned `rows` arrays in one JSON array in `$usage`. A missing or
failed batch needs a retry. A successful empty result counts as a checked
window. Read every distinct T2 PR through G1 and write `$github` as a JSON
array with `number`, `state`, `head_sha`, `head_branch` and `checks` (`passed`,
`pending`, `failed` count, `incomplete`). Stop the refresh if any source
receipt is missing. After validating the candidate's unique run IDs and source
counts, replace the prior dataset with the candidate.

On refresh keep `$since_utc` at the original start and advance the cutoff.
This revisits runs and PRs that were still open at the previous cutoff. Keep
the source exports for exact replay, since a live T3 projection can change as
runs settle. Use the run ID as the key if combining independent time ranges.

For loop outcomes, run
`uv run python scripts/factory/improvement_loop.py ledger --router-receipts`
to read cycle outcomes and their `asserted_run_id` references. The ledger
authenticates the cycle writer and checks the ID format. The current ledger
accepts the optional reference when an older pinned blueprint omits it. Verify
from an independent T3 record that the asserted run produced the named `cycle`
before joining it to the dataset. Multiple cycles can name the same run, so investigate
conflicts before scoring. Its recorded `outcome` is a loop-specific signal and
has a different denominator from the PR success table. Keep these receipts with
the refresh that read them and record the ledger read time separately. Earlier
snapshots retain their original ledger export. The routes remain advisory.
