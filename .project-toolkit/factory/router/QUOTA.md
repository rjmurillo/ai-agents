# Quota forecasts and route selection

June owns the candidate order, account bindings, and quota policy. The
orchestrator reads the task class and harness from its assignment, applies
June's policy, and delegates within the returned route. The quality floors and
USD caps in [router.yaml](router.yaml) are proposals for June. The caps apply
per accepted outcome in the selected tier and require a metered dollar basis.
The current picks stay provisional until each class has measured acceptance
and spend. The tier families describe the intended delegation. An observed
historical model may be outside its target tier.

Consumers can read the same table in T3, Copilot, Devin, Factory, agy, Hermes
and Pi. For each task class, look up the harness in `harness_model_ids`.
Use only its own entry. T3 also takes the route's `provider_instance_id`
and `effort`. Devin and agy catalog IDs can encode effort. A missing mapping
means no identifier was verified for that route and harness. June owns any
alternate mapping.
The Factory and Copilot proxy observations in the table give June identifiers
to test at the observed medium effort. They establish transport compatibility
for those requests. A harness launch binding still needs a receipt.

## December 19 replay

| Hub route, final hour before 19:13:43 UTC | Requests and sample | Fresh input tokens | Cached input tokens | Output tokens | HTTP 402 or 429 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codex Sol high | 1,291 (n=1 account) | 2,296,613 (n=1,291) | 186,716,092 (n=1,291) | 350,562 (n=1,291) | 0/1,291 |
| Codex Sol low | 12 (n=1 account) | 196,235 (n=12) | 432,202 (n=12) | 567 (n=12) | 0/12 |
| Codex Luna medium | 47 (n=1 account) | 134,553 (n=47) | 2,659,379 (n=47) | 8,947 (n=47) | 0/47 |

The UTC day replay through 19:13:43 counted 11,785 Sol high requests across
2 observed accounts and 24,733,993 fresh input tokens (n=11,785).
The last request was at 19:07:43.764605. The factory queued three worker
runs at 19:13:33 through 19:13:37 that all failed before starting.
The Sol high stream resumed at 22:10:42.798658 and logged 642 requests
by 22:45. Luna medium and Sol medium both had traffic before that recovery.
The Codex cohort contained zero HTTP 402 or 429 responses (n=15,014
requests through 22:45). The interruption establishes when requests
stopped and recovered. Its cause and the amount of quota remaining at
19:07:43 are unknown.

The separate `hub.errors` replay from 18:45 to 22:45 UTC found 2 Sol
responses with upstream HTTP 200 and client HTTP 502 (n=2). They occurred
at 18:49:21 and 18:50:38 UTC. It found 1 Astra response with the same
statuses at 22:29:35 (n=1).

The replay used `BURN_QUERY` for the final hour. The day query used the same
live-account filter on Codex traffic from 00:00 to 22:45 UTC. Grouped by
served model and effort, it split at 19:13:43 UTC and counted requests,
summed fresh input, took the final earlier and first later timestamps and
counted HTTP 402/429 on both upstream and client status fields. Account
identifiers and the underlying meter data stay private.

Two Neon proxy routes illustrate why model names alone cannot establish
headroom. Devin's `devin/gemini-4-neon` request at medium effort returned 33
HTTP 2xx responses and 1 observed 402/429 (n=34). Antigravity's
`gemini-4-neon-xhigh` at medium effort returned 1 HTTP 2xx and 372
observed 402/429s (n=373). Both observations use one account per route.
The repository has no task-level quality receipts for either cohort.

Two native Antigravity samples from one local signed-in account reported
33.66% Gemini weekly headroom (n=2 samples) and 100% five-hour headroom
(n=2). The weekly meter was flat and the reset time changed on the five-hour
meter, so the pair supported zero exhaustion forecasts. The third-party
meter supplied no reset time (n=2 samples). The local account has no verified
binding to a Hub account.

## Dispatcher input

1. Run `python -m scripts.factory.router_quota --as-of <UTC timestamp> --minutes 60`.
   Send the resulting query and parameters to the Hub gateway. It returns
   observed requests and each token bucket by provider, account, model, and
   effort. Save only in private storage, then run
   `python -m scripts.factory.router_quota --result <private result JSON> --minutes 60`.
   Use the same window duration for both commands. The reported rates are
   per hour. An absent row means this window observed no requests for the
   route. The privacy boundary includes the Hub account identifiers.
2. Sample the effective quota meters for each approved account and model.
   Codex CLI 0.179.0 exposes `account/rateLimits/read` in its app server.
   Use the configured provider account's read-only session. Verify the
   account binding independently of the Hub username. Verify that the
   selected provider instance or credential route actually uses that
   account. For a pooled instance, cover every account the launch can use
   before declaring the pool ready. Preserve every
   applicable limit ID and its primary and secondary windows separately.
   A shared meter must be attached to every candidate that consumes it.
   Preserve provider-reported denial of ordinary usage. Mark the route's
   metering incomplete when any effective limit or its scope is unknown.
   For Codex, run
   `python -m scripts.factory.router_codex_meter <private binding JSON>`.
   The binding has `route_id`, the authenticated provider `account_id`,
   `limits` mapping IDs to applicable `primary`, `secondary`, or `spend`
   windows, and `samples` containing `observed_at` and the app-server
   `result`. The normalizer checks the account on each response, converts
   reset times, and produces a route entry for the policy. June can put IDs
   proven to meter unrelated work in `unrelated_limit_ids`. An unclassified
   bucket makes coverage incomplete.
   For Antigravity, the command is `agy usage --json`. Run
   `python -m scripts.factory.router_agy_meter <private binding JSON>`
   with `route_id`, June's `account_binding_verified` decision,
   approved `bucket_ids`, and the CLI responses in `samples`. Add
   `observed_at` to each sample. The Gemini and third-party groups
   have separate meter IDs. A missing reset leaves that window unavailable.
3. Create a private JSON input with `max_age_minutes`, `horizon_minutes`,
   `reserve_percent`, and ordered
   `routes` approved for the task class and harness. Each route has an opaque
   `route_id`, boolean `metering_complete`, `ordinary_usage_allowed` (true,
   false or null), and `windows` keyed by meter and window name. Each window's
   samples carry `observed_at`, `resets_at` (ISO timestamps), and
   `used_percent` from the provider. Keep the two freshest observations in
   the current reset window. Convert the provider's reset epoch to UTC.
4. Run `python -m scripts.factory.router_quota --policy <private policy JSON>`.
   The live calculation uses the current UTC time. Pass `--replay-at` with
   an explicit timestamp and a historical policy cut at that same time to
   replay provider permissions and samples.
   The forecast calculates remaining percentage and the recent change in
   used percentage per hour. It considers exhaustion within the current
   reset window. It marks stale, flat, decreasing, and cross-reset samples
   unknown for forecasting. A current observation at the reserve, an
   exhaustion forecast within the horizon, or an explicit provider denial
   excludes a route. The first approved route whose applicable windows all
   report headroom wins. A null result goes to June. The computed result is
   a recommendation and does not launch work.

Hub rates measure actual traffic. Provider quotas may aggregate several
routes and apply weights unavailable in Hub. Headroom and exhaustion use
the provider meter's units. Each provider account still needs an
authenticated meter feed and a verified mapping to enable live selection.
