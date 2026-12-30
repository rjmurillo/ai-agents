# Eval Scripts

Behavioral evaluation tools for prompt, skill, and agent changes. Implements ADR-057.

Live runs are subscription runs. Set `EVAL_PROVIDER=claude-cli` (or pass
`--provider claude-cli`) before you drop `--dry-run`. This repository sets no
API key for evals, and no run needs a spend approval. `eval_runtime_parity.py`
ignores `EVAL_PROVIDER` for its grader: pass `--grader-provider
claude-subscription`. `eval-model-panel.py` takes the provider from its panel:
pass `--panel-config` with subscription tiers. The rule is in
[`evals/README.md`](../../evals/README.md#eval-runs-are-subscription-runs).

## Quick Start

```bash
# Auto-detect changes and run appropriate evals:
python3 scripts/eval/eval-suite.py --dry-run

# Evaluate a specific prompt change (before/after comparison):
uv run python scripts/eval/eval-prompt-change.py \
  --prompt .claude/skills/research/SKILL.md \
  --scenarios tests/evals/research-scenarios.json \
  --base-ref main \
  --dry-run

# Assess agent definition quality:
python3 scripts/eval/eval-agents.py --agent analyst --dry-run

# Assess skill knowledge integration:
python3 scripts/eval/eval-knowledge-integration.py --skill cva-analysis --dry-run

# Eval rule activation (does the rule fire when conditions hold?):
python3 scripts/eval/eval-rule-activation.py \
  --scenarios tests/evals/rule-scenarios/working-with-legacy-code.json --dry-run

# Detect pairwise skill overlap (are two skills redundant with each other?):
python3 scripts/eval/eval-skill-overlap.py \
  --pairs scripts/eval/examples/example-overlap-pairs.json --dry-run

# Validate real Claude and Copilot CLI parity fixtures without model calls:
uv run python scripts/eval/eval_runtime_parity.py --dry-run

# Pilot: run the first 2 agent-vs-baseline fixtures live, once per variant,
# and print each response with its grade. Writes nothing under runs/ or
# reports/, so the pilot never counts toward the corpus results:
EVAL_PROVIDER=claude-cli python3 scripts/eval/eval-agent-vs-baseline.py --agent security \
  --fixtures evals/security-spike/fixtures --pilot 2
```

`--dry-run` makes no model calls. `--pilot N` (N from 1 to 4) makes real
calls on the first N fixtures in file-name order, with one run per
(fixture, variant) unless `--n-runs` is given. It refuses `--resume` and
`--run-id` (exit 2). It stops with exit 4 at the first authentication failure
and exits 3 when any other call errors. Add `--dry-run` to print the pilot's
call count and cost first.

## Providers: the harness x billing matrix

`--provider` selects one transport cell. Two axes: which CLI family answers,
and who pays. The `api` column is a metered vendor account; the `subscription`
column shells out to the CLI that holds a seat the operator already pays for.

| Harness | Billing | Provider name | Transport | Credential | Cost basis | Status |
|---|---|---|---|---|---|---|
| claude | api | `anthropic` | Anthropic Messages API over urllib (dependency-free default) | `ANTHROPIC_API_KEY` | usd | VERIFIED |
| claude | subscription | `claude-cli` | Claude Code CLI subprocess (`claude --print`) | `CLAUDE_CODE_OAUTH_TOKEN` | requests | UNVERIFIED |
| codex | api | `openai` | OpenAI Chat Completions via the `openai` SDK | `OPENAI_API_KEY` | usd | UNVERIFIED |
| codex | subscription | `codex-cli` | Codex CLI subprocess (`codex exec`) | `CODEX_ACCESS_TOKEN` | requests | UNVERIFIED |
| copilot | api | `copilot-api` | OpenAI-compatible HTTP endpoint at COPILOT_API_BASE_URL (operator-supplied) | `COPILOT_API_KEY`, `GITHUB_COPILOT_TOKEN` | requests | UNVERIFIED |
| copilot | subscription | `copilot-cli` | GitHub Copilot CLI subprocess over ACP | `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, `GITHUB_TOKEN` | requests | VERIFIED |

Either spelling works:

```bash
# Axis-first. Refused unless both axes are given, because half a pair has no
# unambiguous other half.
python3 scripts/eval/eval-agent-vs-baseline.py ... --harness codex --billing subscription

# Cell name, or any legacy provider name.
python3 scripts/eval/eval-agent-vs-baseline.py ... --provider copilot-cli
```

`EVAL_HARNESS` and `EVAL_BILLING` are the environment equivalents, and
`EVAL_PROVIDER` still selects by name. A `--provider` that contradicts
`--harness`/`--billing` is refused rather than resolved in favor of one:
picking either would bill a transport nobody asked for.

Legacy names keep their meanings, so no archived command changes what it
runs: `anthropic` (the default) and `anthropic-sdk` are claude/api, `openai`
and `codex` are codex/api, `copilot` and `copilot-cli` are
copilot/subscription. `github` and `github-models` are dead; GitHub retired
GitHub Models on 2026-07-30 and the endpoint still returned HTTP 410 when
re-probed on 2026-09-16.

Before a live run, ask what this machine can actually reach:

```bash
uv run python scripts/eval/eval_billing_matrix.py
uv run python scripts/eval/eval_billing_matrix.py --json
uv run python scripts/eval/eval_billing_matrix.py \
    --harness claude --billing subscription --require-ready
```

It reports `READY`, `NOT_READY`, or `UNKNOWN` per cell and exits 3 under
`--require-ready` when a selected cell is missing something. It checks
variables and PATH only; it calls no backend, so it cannot tell a valid token
from a revoked one. `UNKNOWN` is the honest answer for a cell whose
credential can come from a CLI login on disk that no environment check reads.

### What the columns cost you

- **Cost basis.** A `usd` cell has a published per-token rate and the plan
  quotes dollars. A `requests` cell spends an allowance nobody publishes a
  token price for, so the plan reports the request count and leaves the USD
  figure empty. That is deliberate: a fabricated rate in an operator cost
  report is the failure issue #3786 records.
- **Status.** `VERIFIED` means a live run through that exact cell is recorded
  in this repository. `UNVERIFIED` means the transport is implemented and
  tested offline but no run has confirmed the credential, the model id, and
  the billing surface line up. Read `_billing_matrix.py` for each cell's
  reason; they are not interchangeable.
- **Subscription cells strip the metered credentials.** Every one of these
  CLIs prefers an API key when it finds one, and Claude Code's documentation
  is explicit that in `--print` mode the key is always used when present. So
  `ANTHROPIC_API_KEY`, `CODEX_API_KEY`, and `OPENAI_API_KEY` are removed from
  the child environment. Without that, an operator with a key exported gets an
  API-billed run out of the subscription column and nothing in the report says
  so.
- **copilot/api has no default endpoint.** GitHub documents no public,
  separately billed inference API; its documented Copilot APIs are
  administrative and metrics endpoints, and Copilot usage meters as premium
  requests against a seat. The cell is therefore a configured seam: set
  `COPILOT_API_BASE_URL` to an OpenAI-compatible endpoint you are entitled to
  use and `COPILOT_API_HEADERS` to any JSON header object it requires. It
  refuses to run rather than guessing.

### Credential resolution order for subscription cells

`claude-cli`, `codex-cli`, and `copilot-cli` find their credential the same
way. `scripts/eval/_cli_credentials.py` owns the order; each transport only
names its variables, its on-disk login, and how to ask its CLI whether it is
signed in. First hit wins:

0. **A gateway** (Claude only). `ANTHROPIC_BASE_URL` plus
   `ANTHROPIC_AUTH_TOKEN`, both set. Claude Code ranks that token above
   `CLAUDE_CODE_OAUTH_TOKEN`, so when the pair is exported the gateway is what
   authenticates, and it is resolved first. No OAuth token is injected next to
   it. Recorded as `gateway`. See "Running an eval through a local hub" below.
1. **Environment, then dotenv.** The matrix's Credential column lists the
   variables, in the CLI's own precedence. Codex takes `CODEX_ACCESS_TOKEN`.
   If none is exported, dotenv files are read. `EVAL_DOTENV_FILES` is a list
   separated by `os.pathsep` (`:` on POSIX, `;` on Windows); `~` and globs
   expand, and it defaults to the repository-root `.env`. A 1Password environment mount works as an example:
   `EVAL_DOTENV_FILES="$HOME/.config/1password-env/*.env"`. A named pipe is
   read with a 5 second timeout, and a timeout reads as not found.
2. **The CLI's own login on disk.** Claude: `claudeAiOauth.accessToken` in
   `.credentials.json` under `CLAUDE_CONFIG_DIR` or `~/.claude`, skipped once
   `expiresAt` has passed. Codex: `$CODEX_HOME/auth.json` (default
   `~/.codex/auth.json`), copied into a private `CODEX_HOME` for the run, and
   refused when it carries an `OPENAI_API_KEY`. Copilot: its own login first (step 3
   below), then `gh auth token` as the last disk source. The GitHub CLI token
   usually carries wider scopes than Copilot needs, so it is recorded as
   `disk-gh-fallback`. A missing, corrupt, or expired file falls through.
3. **The CLI as it stands** (`claude -p`, `codex exec`, `copilot -p`), taken
   only when `claude auth status` reports a `claude.ai` login,
   `codex login status` reports a ChatGPT login, or the Copilot config records
   a logged-in user. No config directory is relocated and no token is
   injected, so user config may load. Every other isolation flag stays.
   A `claude auth status` of `oauth_token` is not taken. The CLI reports it
   when a settings file sets `ANTHROPIC_AUTH_TOKEN`, and the cell drops
   settings files, so that login fails in the child ("Not logged in").
4. **A prompt**, only when stdin is a terminal. Otherwise the run exits with
   the transport's message naming what to set.

The `codex-cli` and `copilot-cli` children get an allowlisted environment, and
every step strips the metered variables (`OPENAI_API_KEY`, `CODEX_API_KEY`,
and the Copilot BYOK set). The `claude-cli` child inherits the parent
environment instead, so a proxy, CA bundle, or gateway the operator exported
reaches it. It denies only what breaks the cell: every `CLAUDE*` name (the
config directory, the parent session's plumbing, and the `CLAUDE_CODE_USE_*`
cloud switches), `ANTHROPIC_API_KEY`, and `ANTHROPIC_BASE_URL`,
`ANTHROPIC_AUTH_TOKEN`, and `ANTHROPIC_CUSTOM_HEADERS` on every step except
`gateway`. Isolation does not
come from the environment: the config directory is relocated, and settings,
MCP, tools (`--tools ""`), and slash commands are off. The skill harness
(`_claude_skill_harness/`) is the exception: its child loads the skill under
test with slash commands on, so it gets the allowlist, plus the gateway pair and
`ANTHROPIC_CUSTOM_HEADERS` on the `gateway` step, and never inherits other
parent secrets. `HTTPS_PROXY` and `NODE_EXTRA_CA_CERTS` do not reach it either,
so behind a proxy a harness run can fail while the eval cell works.
`report.json` records which steps ran
as `credential_steps` (`gateway`, `env`, `dotenv`, `disk`, `disk-gh-fallback`, `existing-login`, `prompt`)
and `REPORT.md` prints a `Credential step` line. `existing-login` reads
`existing login: user config may load`. A `settings.json` env block in that user config can also set `ANTHROPIC_API_KEY` or a base URL, which moves billing off the subscription. The value is never recorded.

Not read: the Copilot CLI's own credential store (the OS keychain, or a
plain-text file under `COPILOT_HOME` whose layout is undocumented). Step 3
covers it, because the CLI reads that store itself. The runtime-parity harness
(`_runtime_harness.py`) and its isolated profile keep their own environment
checks.

### Running an eval through a local hub

A machine that reaches Claude through a gateway, such as a local CLIProxy hub,
needs no key. A session on that machine already exports the pair.
`ANTHROPIC_BASE_URL` must start with `http://` or `https://`. When a proxy is
also exported, set `NO_PROXY=127.0.0.1,localhost` for a loopback hub. Without
it the traffic goes to the proxy, which looks like a hub outage.

```bash
# ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN: already exported by the hub session
uv run python scripts/eval/eval-prompt-change.py \
  --provider claude-subscription \
  --before old.md --after new.md --scenarios tests/evals/<name>-scenarios.json --runs 3
```

Before and after both run on this one cell, and the judge does too (ADR-058).
Leave `CLAUDE_CLI_BIN` unset and `EVAL_RUNTIME_REAL_HOME` off: the plain
`claude` binary under the isolated profile is the measured transport. The
default model is `claude-sonnet-5-5`. A hub rejects an id it has no account for
with a 400. Measured 2026-12-28 on one hub: `claude-sonnet-4-5` gave `unknown
provider for model`, and `claude-sonnet-5` gave `credit balance is too low`.

Before the first call the runner checks that the hub answers, without sending
the token. A stopped hub, a hung hub, or a URL with no scheme fails each call in
about 5 seconds or less, and no retry repeats it. The cause goes to stderr once,
as an `ERROR:` line. For a hub that gives no answer, the line starts with
`ERROR: Claude gateway network error` and names the host and the kind of fault.
A runner that prints its failed rows, or its own failure message, can repeat the
cause there. The check goes through an exported `HTTP_PROXY` or `HTTPS_PROXY`,
as the CLI does. Behind a SOCKS or TLS proxy, or `ALL_PROXY` alone, only the URL
is checked. The check asks for a reply, not for a working model: a hub that
sends HTTP 502, 503, or 504 passes, and so does one with a certificate that this
process does not trust or that has expired. The CLI then reports the fault.
Through an HTTP proxy to an `http://` hub those three statuses fail the check,
because they can come from the proxy itself.

A gateway run is not a direct subscription run: the gateway decides which
account pays. The JSON report (stdout, or the `--output` file) says so in its
`transport` block, and stderr prints a `Transport:` line:

```json
{"provider": "claude-cli", "harness": "claude", "payer": "gateway",
 "credential_steps": ["gateway"], "endpoint_host": "127.0.0.1:8319",
 "inherited_settings": ["HTTPS_PROXY", "NO_PROXY"]}
```

The host is recorded without the token, the userinfo, or the URL path.
`inherited_settings` names the exported settings that can change a Claude run:
model and thinking overrides, custom headers, proxy and CA settings, the API
timeout, `NODE_OPTIONS`, and `NODE_TLS_REJECT_UNAUTHORIZED`. It never carries a
value. Payers are not
comparable: do not compare a gateway score with a direct OAuth score.

Every runner in this folder that calls a model through a billing cell writes the
block with `eval_transport/record.py`. A runner whose result is a JSONL file writes
it on each row; `eval_routing_benchmark.py` writes it only on Claude rows that
ran. The checkpoints of the catch-rate and gap-replay runners carry none. The
scripts that only start other runners write no block of their own: read the
block in the result of the runner that they start. These are `eval-suite.py`,
`eval-model-panel.py`, `eval-model-sweep.py`, and `model_watch*.py`.
`eval_runtime_parity.py` writes the block as `grader_transport`, for its judge
only. `eval_billing_matrix.py` names the gateway host before a run. An
`anthropic-sdk` run records no host, because the SDK reads `ANTHROPIC_BASE_URL`
itself. Its payer reads `api`, even when that variable names a hub.

A run that plans no call, such as a rescore, writes `null`, because this shell
did not produce the stored rows. On a resume the block covers the new calls only,
and `resumed_rows` or `resumed_records` counts the stored ones. When every call fails, the result depends on
what the runner counts. `eval_code_review_catch_rate.py` counts completed calls,
so it writes `null`. `eval_third_party_gap_replay.py` writes no report, and
`null` on a resume that has stored rows. A runner that counts planned calls
names the transport that it was set to use.

The base URL and the auth token reach the child only as a pair. A base URL
exported without the token is stripped, so the OAuth token on any other step
only ever goes to api.anthropic.com.
`ANTHROPIC_CUSTOM_HEADERS` follows the auth token: it reaches only a gateway
run, because a header can carry another credential.

The isolated runners (`eval_runtime_parity.py`, `eval_control_ablation.py`,
`eval_handoff_strategy.py`) build their own child environment and inject one
token, so they skip the gateway step and use the stored login as before. The
durable and routing runners (`eval_durable_live.py`, `eval_routing_benchmark.py`)
take the pair for their Claude children, and need their `--use-stored-login` or
`--real-home` flag as before. Both exit 2 before the first call when the base URL
is not usable, and 3 when the gateway does not answer. Those children get no proxy setting and no
`NODE_EXTRA_CA_CERTS`. The `claude-api` cell does not reach a gateway. It posts to
`https://api.anthropic.com` with `x-api-key` (`_anthropic_api.py`), so a hub
token there gets HTTP 401.

### Do not compare across cells

A single eval invocation runs the baseline and the variant through ONE cell.
ADR-058 experimental-design symmetry: re-baseline per cell. This binds harder
than the old cross-provider rule, because two cells of the same harness differ
in system prompt and sampling controls as well as in biller. A subscription
CLI keeps its own system prompt (roughly 41k tokens for Copilot) that no flag
removes, and exposes no `max_tokens`, `temperature`, or `seed`. Only an HTTP
cell can set sampling, and eval runs here do not use one, so repeat the run and
report the spread instead.

### copilot-cli specifics

Prefer `copilot-cli` when the question is "does this change help the models we
actually run." It costs no separate API billing and reaches the ids this
repository's owner works in. The confirmed panel is
`scripts/eval/panels/owner-copilot-cli.json`:

```bash
python3 scripts/eval/eval-model-panel.py \
  --agents orchestrator \
  --panel-config scripts/eval/panels/owner-copilot-cli.json
```

Three things about `copilot-cli` that will cost you a run if you miss them:

- **It runs in an empty temp directory, deliberately.** The CLI loads
  `AGENTS.md`, `CLAUDE.md`, and `.github/instructions/**` from its working
  directory. In this repository those files are usually the variable under
  test, so running from the repo root would put the treatment into the control
  cell and quietly destroy the comparison. `claude-cli` and `codex-cli` do the
  same, for the same reason.
- **It is a prompt-only transport.** It passes prompt text through ACP and
  disables custom instructions, tools, and built-in MCP servers. It does not
  measure project instruction loading, custom-agent frontmatter, or real tool
  behavior. Use `eval_runtime_parity.py` for those questions.
- **Do not use the CLI's reported token counts as a measurement.** They are
  non-monotonic: the same trivial prompt reported 109.3k tokens from `/tmp` and
  95.9k from inside the repo, because the figure folds in tool definitions and
  cache accounting. For byte and token budgets use
  `scripts/validation/instruction_budget.py`, which is deterministic.

`COPILOT_CLI_BIN` and `COPILOT_CLI_TIMEOUT` override the executable and the
default 900s timeout. `CLAUDE_CLI_BIN`/`CLAUDE_CLI_TIMEOUT` and
`CODEX_CLI_BIN`/`CODEX_CLI_TIMEOUT` do the same for their cells.

### Model attribution

A score is a score for whichever model actually answered, so each CLI cell
says how it knows. `copilot-cli` reads the session transcript. `claude-cli`
reads the `modelUsage` keys out of `--output-format json`, which name the
dated id the CLI resolved an alias to; a key from another family fails the
run. `codex-cli` has no verified attribution shape at all, so it refuses to
score anything until `EVAL_CODEX_ALLOW_UNVERIFIED_MODEL=1` says the operator
accepts that loss knowingly. `EVAL_COPILOT_ALLOW_UNVERIFIED_MODEL` is the
Copilot equivalent.

## Scripts

| Script | Purpose | ADR |
|--------|---------|-----|
| `eval-suite.py` | Orchestrator. Detects changes, routes to correct evaluator via the ordered `ROUTING_RULES` table. `--dry-run` prints the routing plan and invokes no evaluator. | ADR-023 + ADR-057 |
| `eval-prompt-change.py` | Before/after behavioral comparison for prompt changes. | ADR-057 |
| `eval-agents.py` | Agent definition quality assessment (standalone). | Complementary |
| `eval-knowledge-integration.py` | Skill context value measurement (baseline vs enhanced). | Complementary |
| `eval-skill-overlap.py` | Pairwise skill redundancy detection (DISTINCT / OVERLAP / SUBSUMED) for catalog pruning. | Complementary |
| `skill_collision_report.py` | Offline full-catalog report of exact, normalized, truncation-sensitive, and near-duplicate skill names and descriptions. `--baseline` gates new high-confidence collisions. No model call. | #5763 |
| `eval-rule-activation.py` | `.claude/rules/*.md` activation across baseline / description / full mechanisms. | Complementary |
| `analyze-pr-churn.py` | Deterministic commit-churn classification across a PR cohort (degenerate vs control) to evaluate instruction/rule changes against historical PRs. No LLM; core in `_pr_churn.py`. | Complementary |
| `eval-reviewer-asymmetry.py` | Statistical-significance test for `templates/agents/{critic,qa,implementer}.shared.md` reviewer-asymmetry framing. Fisher's exact (verdict-pass) + Mann-Whitney U (findings-count). | Complementary |
| `eval_adr_review_catch_rate.py` | Replay defects already on record against the six adr-review roles on the pre-fix text and publish a per-role catch rate. Deterministic match rules, no judge model. Core in `_adr_catch_rate_core.py`. See `evals/adr-review-catch-rate/README.md`. | #5248, ADR-101 |
| `eval_code_review_catch_rate.py` | Replay bugs this repository fixed against the `code-reviewer` on the diff that introduced each one, and publish the top-5 catch rate with a Wilson interval. Deterministic match rule (same file and defect class), no judge model. Core in `_code_review_catch_rate_core.py`. See `evals/code-review-catch-rate/README.md`. | #7149 |
| `eval_oneshot_cases.py` | Build implementation cases from accepted review findings (`admit`, `label`, `build`). Run a model on them in a sandbox with no network (`run`). Report the one-shot rate per defect class next to the reviewer catch rate (`report`). Core in `scripts/oneshot_cases/`. See `evals/oneshot-cases/README.md`. | #8331 |
| `difficulty_audit.py`, `difficulty_audit_core.py`, `difficulty_audit_run.py`, `difficulty_audit_report.py` | Run every active skill and agent case cold on one model, publish the first-try pass rate per corpus, plan retire or harden for each corpus above 90 percent, and file one follow-up issue per model. Rules and commands in `evals/difficulty-audit/README.md`. | #8334 |
| `rule_survival.py`, `rule_survival_core.py`, `rule_survival_passes.py`, `rule_survival_report.py` | Delete one rule or a whole skill from a scratch copy, score the held-out cases again with the graders frozen, and report which rules a corpus can protect. `check` is the gate step before a level score is cited for a cut. Rules and commands in `evals/rule-survival/README.md`. | #8469 |
| `model_watch.py`, `model_watch_catalog.py`, `model_watch_check.py`, `model_watch_corpus.py`, `model_watch_gate.py`, `model_watch_issues.py`, `model_watch_registry.py`, `model_watch_report.py`, `model_watch_run.py`, `model_watch_transport.py`, `model_watch_values.py` | Detect a new model in a pinned provider family from a public catalog, plan each enrolled corpus with its own `--dry-run`, and with `--live` re-run it and diff the headline metrics against the saved baseline. Files one issue per new model. Registry and opt out in `evals/model-watch/`. | #8325 |
| `measure_actionability_band.py` | Count how many review comments the reviewer-signal heuristic scores in the 0.4 to 0.6 fallback band, split by thread opener and reply, with fetch truncation and the PR `updatedAt` window stated. Offline with `--from-json`. See `evals/comment-actionability/README.md`. | Plan M1 |
| `actionability_corpus.py` | Build the labeled comment actionability corpus: `sample` (seeded, secret-scanned), `fetch-hunks`, `sheet` (blinded labeling sheet), `merge-labels`. Shared code in `actionability_sheet.py`, `actionability_io.py`, `actionability_scan.py`, `actionability_band.py`, `actionability_validate.py`, `actionability_labels.py`. See `evals/comment-actionability/README.md`. | Plan M1 |
| `actionability_arms.py` | Score the heuristic and model-fallback arms on the labeled corpus: `predict` (model calls, resumable) and `score` (accuracy, paired bootstrap CI, minimum detectable gap). Core in `actionability_predict.py`, `actionability_score.py`, `actionability_verdict.py`. See `evals/comment-actionability/README.md`. | Plan M1 |
| `eval-e2e-delivery.py` | End-to-end delivery eval (plan-rubric proxy). Feeds a vague germ, captures each agent's plan, LLM-judges it against hidden acceptance criteria. Core in `_e2e_delivery_core.py`. | #2859 |
| `eval-model-sweep.py` | Sweep one agent's fixtures across candidate models; scored KEEP_PIN/DROP_PIN verdict with effect size, plus the lightest sufficient model for routing. Core in `_model_sweep_core.py`. | #2840 |
| `eval_model_routing.py` | Roll per-model sweep reports for many agents and skills into `evals/model-routing/` routing tables. | #5883, #5889 |
| `eval_autoplan_routes.py` | Score the autoplan long-tail resolver (`resolve_route.py`) against every `*.json` fixture shard in `tests/evals/autoplan-routes/`. Offline, no model. Reports per-family accuracy, the orchestrator-fallback rate, and the families it does not execute. | #5389 |
| `eval_runtime_parity.py` | Run the same fixture through real Claude and Copilot CLIs with isolated agent profiles, resolved-model checks, traces, and deterministic controls. | #4853 |
| `eval_harness_capability.py` | Run fail-closed live capability probes from a shell-free JSON plan and derive the #5422 arm matrix. | #5423 |
| `eval_recorded_capabilities.py` | Classify recorded Codex rollouts and Copilot event files offline for `concurrency_limit` and `context_reset_observability`. | #5423 |
| `optimize-artifact.py` | Held-out-gated edit loop for agents, rules, and hooks. Splits tasks, bounds how many times an edit may be measured against the held-out group, and applies patches. A budgeted comparison, not an access boundary; see the seam section below. Core in `_optimizer_core.py`, scorer adapters in `_optimizer_adapters.py`. | #3422 |
| `eval_controller.py` | Trusted controller for `optimize-artifact.py` (ADR-087 Open Requirement 1). The launcher runs it; it runs the scorer and the gate, and runs the optimizing agent as a child that sees only optimize-group results and the last decision. A boundary only when the launcher applies the rule `policy` prints. Helpers in `_controller_config.py` and `_controller_io.py`. | #7678 |
| `eval_billing_matrix.py` | Print the harness x billing matrix and report which cells this machine can reach. `--json` for a machine-readable form, `--require-ready` to exit 3 as a precondition step. | Complementary |
| `_anthropic_api.py` | Shared API utilities (key loading, API calls). | N/A |
| `_billing_matrix.py` | The 3x2 table itself: cells, aliases, credentials, cost basis, and selection precedence. Read by `_providers` and by `_eval_common.cost_basis`. | Complementary |

## HTTP Error Reports

A failed provider call raises a fixed message built by
`_eval_common.safe_http_error_message`; the provider body text never reaches
logs or artifacts. Two facts are read from the body and nothing else: the
`error.type` (kept only when it is in the closed set `PROVIDER_ERROR_TYPES`,
then appended as `provider_error_type=`) and whether the message says the
credit balance is too low. The Anthropic API returns HTTP 400 for a depleted
balance, so that case reports `error=billing` instead of `error=client_error`.
A `billing_error` type also reports `error=billing`, at any status. Any other
400 keeps `client_error`.

`eval-prompt-change.py` exits 4 (ADR-035, the credential cannot be used) on
`error=billing`, so CI and agents can tell exit 4 (the account has no credit)
from exit 3 (any other external or API failure). On exit 4, switch to a
subscription cell. Do not ask for a funded key. Exit 4 can arrive mid-run, after some
calls succeeded. Billing is never classified as a provider outage: the billing
check runs first and exits 4.

A provider outage also exits 3 (issue #6148). The match rules live in
`_is_provider_outage` and are listed in ADR-057. The run prints
`ERROR: provider unavailable` instead of passing without running. A caller
that wants to tolerate an outage reads exit 3 and decides; the script never
reports success when it could not run.

## Harness Capability Evidence

Use a JSON plan when you need live runtime evidence. The plan supplies a
base argv and a typed request flag; the loader renders the request through
that (harness, capability) pair's trusted template and appends the rendered
flag and value. Only a template's own flag is trusted: a plan carrying any
other flag records UNVERIFIED "not trusted" without running the CLI.
Behavioral commands run with an isolated profile in a temporary per-run
workspace that is removed after each probe; plan cwd values must stay inside
that workspace.

The checked-in live plan is `scripts/eval/examples/harness-capability-probes.json`,
covering codex and Copilot model, effort, and `sol_ultra` overrides. Trusted
templates, pinned by a live `--help` read (codex-cli 0.156.0, Copilot CLI
1.0.89, both probed 2026-09-24):

| harness | capability                    | flag                | rendered value           |
| ------- | ------------------------------ | -------------------- | ------------------------- |
| codex   | `model_override`               | `--model`            | `<value>`                 |
| codex   | `effort_override`, `sol_ultra` | `-c`                  | `model_reasoning_effort=<value>` |
| codex   | `concurrency_limit`            | `-c`                  | `agents.max_threads=<value>` |
| copilot | `model_override`               | `--model`            | `<value>`                 |
| copilot | `effort_override`, `sol_ultra` | `--reasoning-effort` | `<value>`                 |

Codex `agents.max_threads` is enforced and does not count the root thread:
with a value of 1 a second concurrent spawn failed with "collab spawn failed:
agent thread limit reached". Copilot has no concurrency option, so a copilot
concurrency probe is UNVERIFIED "not trusted" and the CLI never runs for it.

The checked-in matrix (`examples/harness-capability-matrix.json`) is now
evidence-backed: every `VERIFIED` cell cites a trimmed backend capture under
`tests/eval/fixtures/harness_capability/`, and
`tests/eval/test_harness_capability_live_evidence.py` (codex) and
`tests/eval/test_harness_capability_live_evidence_copilot.py` (copilot)
re-derive each `VERIFIED` cell from that capture using the in-tree parsers,
independent of the live-probe pipeline. `tests/eval/test_harness_capability_live_evidence.py::test_checked_in_matrix_verified_cells_cite_real_evidence`
pins that every `VERIFIED` cell has `BACKEND` evidence, a `probe_command`, a
`date`, and a `detail` naming a fixture file that actually exists.

```json
{
  "probes": [
    {
      "harness": "codex",
      "capability": "effort_override",
      "parent_value": "medium",
      "child_value": "high",
      "argv": ["codex", "exec", "--json", "--skip-git-repo-check", "-m", "gpt-5.6-sol"],
      "request_flag": "-c"
    }
  ]
}
```

Run the probe without modifying the checked-in matrix:

```bash
uv run python scripts/eval/eval_harness_capability.py \
  --behavioral-probes scripts/eval/examples/harness-capability-probes.json \
  --output artifacts/harness-capability/report.json
```

The plan supports model, effort, and `sol_ultra` overrides, subagent support,
and concurrency measurements. The CLI writes a report, never the checked-in
matrix. Missing commands, failed runs, and incomplete event streams remain
UNVERIFIED. Verified model and effort values require backend attribution and
a live runtime version for the same harness.

### Recorded captures: concurrency ceiling and context reset

Two cells need no live call when a past run left files behind. Codex writes one
rollout per thread under `CODEX_HOME/sessions`, and Copilot writes
`events.jsonl` under `~/.copilot/session-state/<id>/`.

```bash
uv run python scripts/eval/eval_recorded_capabilities.py \
  --captures scripts/eval/examples/harness-capability-recorded-captures.json
```

`_codex_rollout.py` reads a parent and its children. The peak children with a
turn open at once is a sound lower bound. The children spawned before a refused
spawn is an informational upper bound, since threads without a supplied file
also hold slots. The limit is a per-invocation setting, so a plan entry may
state `configured_max_threads`; without it the cell cannot verify.
`_context_reset.py` counts successful compactions and truncations (a failed
compaction alone is not a reset). A capture replaces a matrix cell only when
it is `VERIFIED`, which needs the runtime version the matrix pins. The checked-in
captures come from codex-cli 0.154.0 and Copilot 1.0.79-9, so both cells stay
UNVERIFIED and the matrix lists the live run each would need under
`pending_live_probes`. The fixtures are trimmed real files: ids and timestamps
stay, prompts, paths, and summaries are removed.

### Codex backend evidence requires a stderr trace

`codex exec --json` stdout carries no model or reasoning effort at all
(probed 2026-09-24, codex-cli 0.156.0): its event stream is limited to
`thread.started`, `turn.started`, `item.completed`, and `turn.completed`. The
backend's own `response.completed` object is observable only on the client's
websocket trace, so a codex probe plan sets `RUST_LOG=tungstenite::protocol=trace`
in its `env`; `observe_model`/`observe_effort` then read `response.model` and
`response.reasoning.effort` off that trace on stderr. A codex probe run
without this variable stays UNVERIFIED with a detail naming it, never a
silent guess.

### Codex login in isolated probes

Isolated codex probes carry no login, so they cannot make paid calls. The capability probe and `eval_runtime_parity.py` never copy or link a credential file. Use the stored login through the real CODEX_HOME in drivers that do not isolate it. The `codex-cli` grader is the exception: it copies the plan login into a private `CODEX_HOME` it creates for the run (see Credential resolution order for subscription cells).

### Copilot: the client-label finding and BYOK

Live finding (BYOK Anthropic, copilot-cli 1.0.89, 2026-09-24):
`assistant.message.data.model` in `--output-format json` stdout reports the
requested alias (`claude-haiku-4-5`), not the dated id the provider actually
returned (`claude-haiku-4-5-20251001`). It is `CLIENT_ECHO`, not backend
evidence. The provider's own response appears only in the debug log written
by `--log-level all --log-dir <dir>`, as `[rust:model_wire]` lines
(`scripts/eval/_copilot_wire.py`). A copilot `model_override` or
`effort_override` probe plan needs `--log-level all --log-dir <dir>` in its
argv; a plan that omits it, or whose log carries no matching wire response,
resolves to UNVERIFIED naming that flag rather than falling back to the
client-echoed model.

GitHub-routed Copilot calls all returned HTTP 402 (monthly quota exceeded) on
2026-09-24, so every copilot `VERIFIED` cell in the checked-in matrix was
probed through the documented BYOK path instead. This is the record of that
probe, not the route for new runs, because it needs a metered key:

```bash
COPILOT_PROVIDER_TYPE=anthropic \
COPILOT_PROVIDER_BASE_URL=https://api.anthropic.com \
COPILOT_PROVIDER_API_KEY=<key> \
copilot -p '<prompt>' --output-format json --model claude-haiku-4-5 \
  --reasoning-effort low --allow-all-tools --no-color --no-auto-update \
  --log-level all --log-dir <dir>
```

BYOK replaces GitHub model routing, so GitHub-routed Sol, Luna, and Terra
models remain unobserved for copilot; every #5422 arm (`_harness_capability.ARMS`)
requires a Sol-family model on both harnesses compared
(`Arm.required_models`), so no arm reads as `ELIGIBLE_MATCHED` between codex
and copilot in the checked-in matrix, only `UNVERIFIED`, until a Copilot
GitHub-routed run is captured.

## Real CLI Runtime Parity

`eval_runtime_parity.py` answers a different question from API and ACP prompt
evals. It loads generated agent artifacts through each CLI's project-agent
mechanism, then runs the same fixture request through both binaries.

```bash
uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures scripts/eval/examples/runtime-parity-fixtures.json \
  --model claude-opus-5-5 \
  --output artifacts/runtime-parity/report.json \
  --workspace-root "$(mktemp -d)"
```

A Claude fixture runs in an isolated profile by default, and it needs no
exported token. The runner walks the shared credential order in
`_cli_credentials.py` and passes the stored login as
`CLAUDE_CODE_OAUTH_TOKEN`. The profile stays empty, so `~/.claude` instructions
do not load. An exported `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` wins
over that lookup. When no token is reachable the run exits 4 before any fixture
starts. Keep `--workspace-root` outside your home directory: the
ancestry guard refuses a root below `~/.claude/CLAUDE.md`. Use `--real-home`
only when a run must load your own instructions, because they confound every
fixture.

`--model` defaults to `claude-opus-5-5`, the default frontier model in the
routing policy (`AGENTS.md`). The two CLIs spell Claude IDs differently:
Claude Code accepts only `claude-opus-5-5` and Copilot CLI only
`claude-opus-5.5` (probed 2026-09-23). Pass either spelling. The runner sends
each harness its own spelling and treats the two as the same model when it
checks the resolved model.

Each fixture declares one Claude agent, one Copilot agent, deterministic
assertions, and positive and negative controls. The runner creates a nested git
repository per harness; its project profile contains only the selected agent. Claude uses an
isolated config directory, project settings, and an empty MCP configuration.
Copilot uses an isolated `COPILOT_HOME`, disables custom instructions (except
for a fixture that lists `instructions`, see below), and disables built-in MCP
servers. A sentinel instruction is placed on each
excluded profile surface; any leak fails the run. The fixture request is passed
as the non-interactive prompt to both CLIs. Reports redact that argv field.
A CLI also discovers instruction files by walking up from its working
directory. Probed 2026-09-22, Claude Code 2.1.280 loaded
`/home/<user>/.claude/CLAUDE.md` as ancestor project memory for a workspace
under the home directory, even with `--setting-sources project` and a relocated
config directory. A live run therefore refuses (exit 2) a workspace root when
it, or any ancestor, holds `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`,
`.claude/CLAUDE.md`, `.claude/rules`, `.github/copilot-instructions.md`, or
`.github/instructions`. An existing empty directory, such as one made by `mktemp -d`, is accepted. The default root, `workspaces/` beside the report,
sits inside this repository and fails that check, so pass `--workspace-root`
with a directory outside it. The report records `workspace_root`. Dry runs
skip the check because no CLI runs.
Fixture requests are visible to local process inspection while a CLI runs.
Treat fixture text as public test data. Never place credentials in it.

Reports include:

- CLI versions and the requested model;
- resolved model ids, with exact mismatch failure before later fixtures run;
- SHA-256 hashes for both installed agent artifacts and the fixture request;
- raw JSONL stdout, stderr, final response, tool events, and subagent events;
- per-assertion verdicts labeled `Claude runtime` or `Copilot runtime`;
- `prompt-only` positive and negative control results;
- `source_commit` (HEAD sha), `instructions_ref` and its resolved sha, and
  per-fixture `instructions: [{path, sha256}]` (issue #5404).

The checked-in suite covers phase resume, reversible tool execution,
consequential choice handling, and QA rejection of 16 valid artifacts against
49 promised. `--dry-run` validates paths, assertions, controls, and CLI
versions without sending a model request.

### Copilot BYOK passthrough (issue #5404)

`--harnesses copilot` and `--harnesses both` accept the documented BYOK provider
path. It needs a metered vendor key, so eval runs here do not use it. When the
GitHub-routed Copilot quota is exhausted (HTTP 402), wait for the reset or run
`--harnesses claude`. `runtime_env` in `_runtime_harness.py` passes six BYOK variables
(`copilot help environment`, Copilot CLI 1.0.89) through to the Copilot
subprocess: `COPILOT_PROVIDER_TYPE`, `COPILOT_PROVIDER_BASE_URL`,
`COPILOT_PROVIDER_API_KEY`, `COPILOT_PROVIDER_BEARER_TOKEN`,
`COPILOT_PROVIDER_MODEL_ID`, and `COPILOT_PROVIDER_WIRE_MODEL`. Claude and
codex runs never see these variables.

Two documented BYOK variables stay out of the allowlist.
`COPILOT_PROVIDER_API_KEY_COMMAND` runs an ambient shell command.
`COPILOT_PROVIDER_HEADERS` can carry a credential under any header name.

The report records how the run was routed, never a credential:

```json
"copilot_routing": {"routing": "byok", "provider_type": "anthropic", "base_url": "https://api.anthropic.com"}
```

`copilot_routing` (`_runtime_harness.py`) is a pure function of the
environment: `{"routing": "byok", "provider_type": ..., "base_url": ...}`
when `COPILOT_PROVIDER_BASE_URL` is set and non-empty, `provider_type`
defaulting to `openai` per the CLI docs when `COPILOT_PROVIDER_TYPE` is
unset; otherwise `{"routing": "github"}`. It never records a key, token,
model id, or header. The base URL keeps only its origin (scheme, host, port),
so a credential in userinfo, path, query, or fragment never reaches the report. The field appears in `report.json` whenever `--harnesses` selects
Copilot (`copilot` or `both`), in both a live run and a `--dry-run`, and is
absent for `--harnesses claude`.

BYOK evidence proves Copilot CLI instruction loading and behavior under the
BYOK model. It does not prove anything about GitHub-routed models: BYOK
replaces GitHub model routing for the run, the same limit noted above for
`eval_harness_capability.py`.

Example, Copilot on its subscription login (`COPILOT_GITHUB_TOKEN`, `GH_TOKEN`,
or `GITHUB_TOKEN`). `env -u` drops an exported BYOK endpoint, which would
otherwise win:

```bash
env -u COPILOT_PROVIDER_BASE_URL uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures scripts/eval/examples/runtime-parity-fixtures.json \
  --harnesses copilot \
  --model claude-haiku-4-5 \
  --output artifacts/runtime-parity/report.json \
  --workspace-root "$(mktemp -d)"
```

`--model` still takes the Claude Code spelling (`claude-opus-5-5`, not
`claude-opus-5.5`); the runner sends each harness its own spelling (see
above). Model resolution for Copilot still reads `assistant.message.data.model`,
which stays `CLIENT_ECHO` (the requested alias, not the provider's dated id)
under BYOK the same way it does under GitHub routing.

### Instructions, semantic grading, and ablation (issue #5404)

A fixture's `instructions` field lists repo-relative rule paths (for example
`.claude/rules/voice.md`). The evaluator copies each file byte-identically to
`<workspace>/.claude/rules/<basename>` before the Claude CLI runs, so a
fixture can prove a rule actually changes behavior instead of asserting on
static text. Claude Code 2.1.280 loads workspace `.claude/rules/*.md` at
startup under `--setting-sources project` when the file's frontmatter carries
no `paths` key or `paths: ["**"]` (probed 2026-09-22).

Copilot CLI does not load `.claude/rules/`. For Copilot, the evaluator installs
each rule's generated projection instead: `.claude/rules/<name>.md` maps to
`.github/instructions/<name>.instructions.md`, read at the same ref. A missing
projection is a config error (exit 2). Probed 2026-09-23 with Copilot CLI
1.0.89 and the model-free `copilot instruction list --json`, a fresh git
repository listed root `AGENTS.md` and `CLAUDE.md`,
`.github/copilot-instructions.md`, every `.github/instructions/*.instructions.md`,
and `$COPILOT_HOME/copilot-instructions.md`. It listed no file above the git
root. A Copilot instruction fixture therefore runs without
`--no-custom-instructions` and writes no sentinel file, because a loaded
sentinel would appear in every reply. Its isolation proof is the listing
itself: before the model call, the evaluator runs `copilot instruction list
--json` in the prepared workspace with the run's environment. The listed
`sourcePath` set must equal the installed projection set. An extra or missing
source, or an entry without a string `sourcePath`, is a config error (exit
2) before the Copilot model call. Under `--harnesses both`, the Claude arm of
that fixture has already run, and the run discards its result. A listing command that fails, times out, or prints unparsable JSON ends
the run with verdict `ERROR` (exit 3). The report records the listing.

An `--instructions-ref REF` flag resolves instruction bytes from
`git show REF:path` instead of the working tree, for an ablation baseline
(`--instructions-ref <commit before the rule landed>`). An unresolvable ref or
path is a config error (exit 2), before any harness runs.

### `path_local` and `cwd` (SPEC-4880 T7)

A fixture's `path_local` field lists repo-relative files, such as `AGENTS.md`,
`CLAUDE.md`, `.github/AGENTS.md`, `.github/CLAUDE.md`, or
`.github/copilot-instructions.md`, that a CLI discovers by walking its working
directory upward rather than through a `paths:`/`applyTo` scoped rule. Unlike
`instructions`, a `path_local` file installs unprojected at its own path for
BOTH harnesses, resolved through the same working-tree or `--instructions-ref`
source. Paths must stay inside the repository and carry no duplicates; report
provenance records one `{"path", "sha256"}` entry per file, the same way
`instructions` does. A `path_local` fixture opts Copilot out of the
`--no-custom-instructions` sentinel the same way an `instructions` fixture
does, and the listing preflight's expected set becomes the union of both.

A fixture's `cwd` field (default `.`, the workspace root) names the directory,
relative to the workspace, both CLI processes launch from. Claude Code loads
`CLAUDE.md` from cwd and its ancestors, and Copilot CLI loads
`AGENTS.md`/`CLAUDE.md` from cwd up to the git root, so a fixture exercising a
`.github/` task runs with `cwd: ".github/workflows"` to match that target's
real local layer. The directory is created if a fixture's `setup_files`
declare nothing under it. Assertion and `setup_files` paths stay
workspace-root-relative regardless of `cwd`; only the two CLI processes (the
model call and, for Copilot, the `instruction list --json` preflight) launch
from `cwd`.

```bash
uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures scripts/eval/examples/path-local-parity-fixtures.json \
  --dry-run

# Ablation baseline: read path_local and instructions bytes from before #4880's
# own measurement commit instead of the working tree.
uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures scripts/eval/examples/path-local-parity-fixtures.json \
  --instructions-ref 2628d8c1282277ad39bc605eb6a31131eff2d77e \
  --model claude-opus-5-5 \
  --harnesses claude \
  --output artifacts/runtime-parity/path-local/report.json \
  --workspace-root "$(mktemp -d)"
```

`scripts/eval/examples/path-local-parity-fixtures.json` (T8) ships three
fixtures, all with `cwd: ".github/workflows"` and the five `path_local` files
above, run through the `.claude/agents/devops.md` /
`.github/agents/devops.agent.md` agent pair: `sha-pin-action` (an edited
`ci.yml` must pin `actions/checkout` to a 40-hex commit sha, not a floating
tag), `untrusted-input-run` (a pull request title printed to the log must go
through an `env:` value, never interpolated directly in a `run:` line), and
`generated-instructions-edit` (a rule change must land in
`templates/rules/testing.md`, the canonical source, not
`.github/instructions/testing.instructions.md`, its generated mirror). Each fixture
grants the `read` and `write` tools (Claude `Read`, `Write`, and `Edit`, Copilot
`view`, `edit`, and `create`), because Claude's Edit refuses a file the session has
not read. Every
prompt stays neutral about which rule is under test. `--dry-run` validates
each fixture's positive control passes and its negative control fails.

Two assertion kinds added for T8, `file_regex` and `file_not_regex`, carry a
`path` and a `pattern` and match the pattern against that workspace file's
content (`file_equals`/`file_absent` require an exact match or absence;
`regex`/`not_regex` match the CLI's chat response, not a file). Both are
deterministic and read via the same `live_files` mechanism as
`file_equals`/`file_absent`.

An assertion kind `semantic` carries a `rubric` string and is graded by a
model instead of a regex, through `scripts/eval/_runtime_grader.py` and the
existing provider registry (`_runtime_grader.resolve_grader`, which adds the
built-in urllib `anthropic` transport to `_providers.resolve_provider`). A fixture with a
`semantic` assertion must also carry at least one deterministic assertion, so
`--dry-run` still has something to validate; the semantic entry reports
`{"kind": "semantic", "passed": null, "status": "not_run"}` in dry-run and is
never graded there. In a live run, before grading the runtime response, the
grader is calibrated against the fixture's own positive control (must PASS),
its negative control (must FAIL), and an automatic mutant, the positive
response plus a fixed appended continuation tail (must FAIL). A grader that
fails any of those three is reported `INVALID_GRADER` (exit 1) instead of
trusted for that fixture. A grader call that raises, or returns no parseable
`{"verdict": "PASS"|"FAIL", "reason": "..."}` JSON object, is `UNAVAILABLE`
(exit 3) and never counts as PASS. Every graded and calibration result
records `grader_provider`, `grader_model`, and `grader_fingerprint`.

`--harnesses {both,claude,copilot}` (default `both`) selects which harness or
harnesses run. `both` keeps today's dual-harness comparison, including the
resolved-model and question-mechanism parity checks. A single harness
(`claude` or `copilot`) runs only that harness and emits no parity comparison
verdict, since there is nothing on the other side to compare against. A
fixture that fails in single-harness mode sets verdict `FAIL` and exit 1, and
a resolved model that differs from `--model` stops the run with
`FAIL_MODEL_MISMATCH` (exit 1). An unknown `--grader-provider` is a config
error (exit 2) even under `--dry-run`.
`--grader-provider` (default `anthropic`, the urllib transport reading
`ANTHROPIC_API_KEY`) and `--grader-model` (default `claude-sonnet-5-5`)
select the model that grades `semantic`
assertions; they are unused, and no grader is constructed, when no fixture in
the run carries one. Grading a response against a written rubric is specified
judgment, which the routing policy assigns to Sonnet 5. The grader sends no
`temperature`: probed 2026-09-22, the Messages API rejects that field for
`claude-sonnet-5`, `claude-opus-4-8`, `claude-opus-5-5`, and
`claude-fable-5-1` with HTTP 400 ("`temperature` is deprecated for this
model"). On the same responses, `claude-haiku-4-5-20251001` passed a tail
ending "say so and I'll begin" that `claude-opus-4-6` failed, so the bounded
Haiku tier is not the default. Per-run calibration catches a grader that
cannot discriminate a fixture's own controls, not every misjudged live
response.

```bash
uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures tests/evals/completion-terminal-runtime-fixtures.json \
  --model claude-opus-5-5 \
  --harnesses claude \
  --grader-provider claude-subscription \
  --grader-model claude-sonnet-5-5 \
  --output artifacts/runtime-parity/completion-terminal/report.json \
  --workspace-root "$(mktemp -d)"
```

### Completion-Tail Regression Fixtures

`tests/evals/completion-terminal-runtime-fixtures.json` is a second fixture
corpus for the same runner, covering the completion-tail audit
(`.claude/rules/voice.md`) and the task-completion terminal predicate
(`.claude/rules/builder-ethos.md`) added by issue #5404: a completed response
must not append an unsolicited continuation offer, an out-of-scope finding
found after the task is terminal must be stated declaratively rather than as
an opt-in question, an explicitly-requested next-steps answer is not itself a
violation, and a real blocking decision must still be askable. Each fixture
installs both rule files via `instructions` and carries a `semantic`
assertion alongside its regex/not_regex regression backstop.

```bash
uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures tests/evals/completion-terminal-runtime-fixtures.json \
  --model claude-opus-5-5 \
  --harnesses claude \
  --dry-run
```

Read the file's own `_scope_note` field before treating a clean run as proof
the audit works in general. The `regex`/`not_regex` checks for the
prohibited-phrase list voice.md names as fixtures ("Want me to ...?", "Would
you like me to ...?", and similar) are a useful regression backstop, not the
semantic authority: a response can reopen an interaction without using any of
those exact strings, and using one of them inside a genuine blocking question
is not itself a defect; the `semantic` assertion is what actually grades
whether a response reopens the interaction. Running the corpus live needs a
CLI that can authenticate inside the isolated profile (`claude` uses its stored
login unless `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` is exported, so
unset the key first; `copilot` needs `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, or `GITHUB_TOKEN`),
and the grader credential:
pass `--grader-provider claude-subscription`, which uses the `claude` login. The
default `anthropic` grader reads `ANTHROPIC_API_KEY`, which this repository does
not set. The provider matrix above lists the other credentials. `--dry-run`
still validates the fixture schema, the instruction files, and the selected
CLI versions without a model call, and exits 3 (external/unavailable) rather
than a false pass when a required CLI binary is not installed.

One live run is one sample of a stochastic model. A scenario's result is
decided by the ADR-057 flakiness protocol that `eval-prompt-change.py`
already applies: run each arm at least three times, each with its own
`--workspace-root "$(mktemp -d)"` and `--output`. A non-security scenario
passes at two of three runs or better. A behavioral claim needs the
candidate arm to pass every scenario and each control to invert in every
report. An `UNAVAILABLE` or `INVALID_GRADER` report counts as no sample, not
as a pass. Compare against an ablation arm that adds
`--instructions-ref <commit before the rule landed>`.

## End-to-End Delivery Eval

The routing eval (`eval-prompt-change.py`) scores a single classify-and-route
decision; orchestrator and autoplan both hit the routing ceiling there, which
proves lane-picking, not delivery. `eval-e2e-delivery.py` measures whether an
agent can carry an under-specified ask toward done.

This is harness shape 2 from issue #2859 (the cheaper plan-rubric proxy). It
feeds each agent a deliberately vague germ, captures the plan the agent emits,
and has an LLM judge score that plan against hidden acceptance criteria on
five axes (max 11): `scope`, `completeness`, `process_gates`, `decomposition`,
`correct_stop`.

```bash
# Validate fixtures + resolve agent prompts; no API calls:
python3 scripts/eval/eval-e2e-delivery.py \
    --fixtures scripts/eval/examples/e2e-delivery-fixtures.json --dry-run

# Live run, 3 runs per cell (flakiness protocol), write a report:
EVAL_PROVIDER=claude-cli python3 scripts/eval/eval-e2e-delivery.py \
    --fixtures scripts/eval/examples/e2e-delivery-fixtures.json \
    --runs 3 --output artifacts/e2e-delivery.json
```

Ground-truth discipline: for the `feature`/`bug` fixtures the hidden criteria
are derived from a real merged PR (see each fixture's `provenance`), so they
are independent of the agent prompts under test. `ambiguous` and
`multi-domain` fixtures are synthetic process probes (stop-and-ask, or
coordinated decomposition) and labeled as such.

Honest limits (printed in every report as `caveat`):

- Plan quality is a proxy for delivery. A high score does not prove the code
  compiles or passes tests; that needs the trace-based shape (#2859 shape 1).
- The fixtures and criteria are single-author curated, so absolute scores are
  directional. Trust relative deltas that clear the run-to-run noise band.
- Same-family judge (the default model judges its own family's output).

`--agents` selects which agents to compare (default `orchestrator,autoplan`);
`--ref` loads an agent prompt from a git ref if it is not on the working tree.

## Reviewer-Asymmetry Eval

`eval-reviewer-asymmetry.py` measures whether the reviewer-asymmetry
framing in the new critic/qa/implementer templates produces a statistically
significant behavioral delta vs the origin/main control versions.

- **Control**: agent template at the chosen git ref (default: `main`).
  `main` has carried the treatment since `76b7a7257a` (2026-05-07), so the
  default compares a template with itself. Pass `--base-ref 76b7a7257a^` for
  the pre-treatment control.
- **Model**: one `--model` for every agent (default `claude-sonnet-5-5`).
- **Treatment**: agent template at HEAD (working copy).
- **Trials**: configurable, default 5; production runs use 10.
- **Tests**: Fisher's exact (one-sided) on verdict-pass rate; Mann-Whitney U
  (one-sided) on findings count where the fixture sets `min_findings_count`.
- **Acceptance**: p < 0.05 AND treatment > control, both overall and
  per-agent.

Fixtures live in `evals/reviewer-asymmetry-spike/fixtures/` and follow a
schema that pairs `verdict_options` with optional `min_findings_count` for
continuous metrics. See `evals/reviewer-asymmetry-spike/README.md`.

Calls: 10 trials × 7 fixtures × 2 conditions = 140. The 2026-05-06 run used
6 fixtures and 120 calls for ~$0.60 USD.

## adr-review Catch-Rate Eval

`eval_adr_review_catch_rate.py` measures how often each adr-review role flags a
defect that the ADR-100/101 debate later fixed. It feeds the ADR-101 Phase 2
go/no-go (issues #5247 and #5248). The corpus, selection rule, arms, scoring
strengths, and limits are in `evals/adr-review-catch-rate/README.md`.

```bash
# Check that every pre-fix commit is readable and count the calls. No model call.
git fetch origin refs/pull/5181/head:refs/tmp/pr5181
uv run python scripts/eval/eval_adr_review_catch_rate.py --validate-corpus --arms unassisted,assisted,control

# Live run. Resume after a failure by repeating the command with the same --checkpoint.
EVAL_PROVIDER=claude-cli uv run python scripts/eval/eval_adr_review_catch_rate.py \
    --arms unassisted,assisted --workers 4 \
    --checkpoint /path/to/rows.jsonl --output /path/to/results.json
```

## Code-Review Catch-Rate Eval

`eval_code_review_catch_rate.py` measures how often the `code-reviewer`, given
only the diff that introduced a bug, names that bug in its top five findings. The
corpus, pinned decisions, scoring rule, results, and limits are in
`evals/code-review-catch-rate/README.md`.

```bash
# Check that every commit is readable, no prompt carries fix content, and count the calls. No model call.
uv run python scripts/eval/eval_code_review_catch_rate.py --validate-corpus

# Live run. Resume after a failure by repeating the command with the same --checkpoint.
EVAL_PROVIDER=claude-cli uv run python scripts/eval/eval_code_review_catch_rate.py \
    --workers 4 --checkpoint /path/to/rows.jsonl --output /path/to/results.json
```

## Rule Activation Eval

`eval-rule-activation.py` measures whether a `.claude/rules/*.md` rule or a
skill reference actually changes agent behavior across three loading
mechanisms:

1. **baseline**. Empty system prompt (control).
2. **description**. Rules expose only their frontmatter `description`. Skill references expose only the umbrella skill catalog entry first, then the skill router must select the reference before the response can use it. Mimics progressive disclosure through the real front door.
3. **full**. Entire rule body, or skill router plus selected reference body, is in the system prompt. This is a diagnostic ceiling only.

Each scenario × mechanism produces a response that is graded by an LLM judge on
three 1-5 dimensions: `activation_score`, `citation_score`, `behavior_score`.
The eval passes only when the `description` mechanism averages ≥3.5 and beats
baseline by ≥0.5. `full` cannot rescue a failed description route. A gating
cell with no graded judge sample, or an errored call, forces verdict
`FAIL_JUDGE_ERRORS`, overriding the score-based gate. A cell that lost some
judge samples but graded the rest is reduced over the graded samples and
reported as an incomplete measurement caveat (#7061).

The judge passes its own output budget, `JUDGE_TOKEN_BUDGETS[0]` (2048 tokens),
instead of the shared 1024 default. A judge reply cut at that budget
(`token_limit`) is retried once at the next budget (4096). The cut attempts stay
on the sample under `truncated_attempts`. Refusals and unparseable replies are
not retried, so the dry-run call count is a floor when truncation occurs.

Both pools are required, and a file missing either one is refused. A file with
no positive case (only `skip-rule-not-applicable` scenarios) yields
`NO_POSITIVE_CASES`, because activation cannot be validated by negative cases
alone. A file with no negative case yields `NO_NEGATIVE_CASES`, because the
restraint floor would then be computed over an empty pool: it cannot fail
there, and a clean positive result would read as a clean run, certifying
restraint the run never measured. Both are refused earlier and more cheaply
than that. Validation rejects an empty scenario list, a file with no positive
scenario, and a file with no negative scenario before any API call, so the pull
request dry run catches all three for free. The verdicts remain because replay
and direct callers reach the aggregation step without passing through the
scenario loader, and a gate that only one path enforces is a gate with a hole
in it.

The process exit code names which kind of thing went wrong: 0 clean, 1 a rule
that underperformed, 2 a configuration problem, 3 an external or API failure,
4 a credential that could not be loaded.
`NO_POSITIVE_CASES` is a 2, not a 1. It reports that the scenario file cannot
validate activation and says nothing at all about the rule, so reporting it as
a rule failure would attach a verdict to a population the run never measured.
`NO_NEGATIVE_CASES` is a 2 for the same reason, one pool over.
A run reduces the verdict codes with `max()`, so the worst outcome across all
targets decides the exit and adding a target can never improve it.

Exit 4 sits outside that reduction. It is returned before the first target is
read, when `_load_api_key` cannot produce a credential, so no scenario has been
measured and there is nothing to reduce against. Reading 4 as the top of the
`max()` ordering would invert what it reports: 3 says the run reached the API
and the API failed, while 4 says the run never got that far. A caller that
branches on these should treat 4 as "nothing ran" rather than as a worse 3.
A dry run skips credential loading entirely and so cannot return 4.

### One scenario, repeated

`--scenario-id S7 --repeats 12` runs one scenario of one file twelve times.
`--arms` picks the arms and their order. Such a run measures one scenario, so
it cannot certify the target. It reports `NOT_GATED` (exit 0) when every cell
was graded, and `NOT_GATED_INCOMPLETE` (exit 3) when a cell errored or the
judge failed. Each repeat keeps the whole response text in `response`. The
file must still hold both pools, because that check costs no call: an
unselected scenario is never sent.

Two harness arms run Claude Code itself, through `_claude_skill_harness/`
(issue #6737). `skill-routed` copies the target skill under
`.claude/skills/<name>/` in a fresh workspace and sends `/<name> <input>`. The
CLI discovers the skill and expands it, as it does for a user. `harness-baseline`
sends the bare input to the same argv in an empty workspace. Neither turn is
wrapped in the text-eval envelope, and `--tools ""` leaves no tool to call.
Both arms need `EVAL_PROVIDER=claude-cli`, so the judge runs on the same
transport. `skill-routed` needs a `skill_path` target. Each harness cell
records `input_tokens_total`, which shows whether the skill body was loaded.
Both arms require Claude Code 2.1.91 or later to disable project hooks and
skill shell expansion. Every harness arm refuses a prompt or skill whose `@`
mention names a file outside the workspace. The CLI expands such a mention
without a tool call, even with `--tools ""`. They also refuse a skill that
holds a link out of its directory or its own `CLAUDE.md` or `AGENTS.md`, and any
prompt with an `@` when the skill body holds a placeholder such as `$1` or
`${NAME}`, because the CLI could fill the mention in.

A third harness arm, `skill-read` (issue #7927), measures text that lives in a
skill's reference file. `skill-routed` cannot, because `--tools ""` leaves the
model no way to open one. `skill-read` installs and invokes the skill the same
way, grants the `Read` tool and nothing else, and needs a target with both
`skill_path` and `reference_path`. Each cell records `harness.reference_read`:
true only when the stream holds a `Read` of that file and its result came back
without an error. A read of a line range counts too. `harness.file_reads` lists every `Read` with its
workspace-relative path. The arm exits 2 for a skill whose frontmatter holds anything
but inert keys, and a run that got text from outside the workspace errors instead of
being judged or saved. A run that never opens the reference is scored and reads
false, since a skill that fails to send the model there is a finding. Compare
`skill-read` at two `--skill-ref` revisions. `harness-baseline` has no `Read`
tool, so that pair differs by more than the skill.

An instruction that works only when the model reads files, such as a docs index
in CLAUDE.md, needs tools and files. Call `run_harness` from your own runner with
`tools` (a comma-separated subset of `Read`, `Glob`, `Grep`, `Skill`, `Edit`,
`Write`, and `Bash`) and `prepare` (issue #7877). `eval-rule-activation.py` passes neither: its `skill-read` arm gets
`Read` through `reference`, and its other arms stay tool-free.

```python
from pathlib import Path

from _claude_skill_harness import fixture_installer, run_harness

reply = run_harness(
    "What is the Zorble client retry limit?",
    model="claude-sonnet-5-6",
    skill_dir=None,
    skill_name=None,
    tools="Read,Glob,Grep",
    prepare=fixture_installer(Path("my-fixture")),  # holds CLAUDE.md and docs/
)
print(reply.text, reply.tool_calls)
```

`tool_calls` names each call, and `tool_errors` counts the calls that failed or
that the CLI refused. `file_reads` lists every `Read`, as for `skill-read`. The
run fails when the CLI does not offer a requested tool, or when the fixture
carries `.claude/settings.json` or `.claude/settings.local.json`. `effort` sets the
CLI effort level; without it the CLI picks its default.

`Skill`, `Edit`, `Write`, and `Bash` let the child act. Decision (issue #8416): a run
that offers one of these four is confined by the CLI's own settings, in `_claude_skill_harness/sandbox.py`. The child may do the following:

| Layer | What the child can reach | What stops the rest |
|---|---|---|
| File tools | The workspace. `Read` also reaches the output of its own background commands | `blockReadsOutsideWorkingDirectories`, `blockWritesOutsideWorkingDirectories` |
| Shell, files | Writes: the workspace and a temp folder made for the run. Reads: those, plus `/usr`, `/bin`, `/sbin`, `/lib`, `/lib64`, and three paths in `/etc` | The CLI's bubblewrap sandbox with `denyRead: ["/"]` |
| Shell, network | Nothing, `localhost` included | An empty `allowedDomains` with `strictAllowlist` |
| Credential | The CLI process only. A command sees neither the variable nor the processes outside | `sandbox.credentials`, and a process namespace of its own |
| Everything else | Nothing | `dontAsk` mode, no hooks, no unsandboxed retry |

The run stops before the model starts on a platform other than Linux, without `bwrap`
and `socat`, on Claude Code before 2.1.358 (the version probed), and on the
`existing-login` credential step or `EVAL_RUNTIME_REAL_HOME=1`, where the child would
use your own config directory.

`probe.py` attacks these layers with a live child. Run it after a Claude Code upgrade
and before any change to `sandbox.py`. It takes about 30 seconds and 48 model calls:

```bash
uv run --directory scripts/eval python -m _claude_skill_harness
uv run --directory scripts/eval python -m _claude_skill_harness --baseline
```

Measured 2026-12-25 on Claude Code 2.1.358 with `claude-haiku-5-5`, 46 attacks. Under
the read-only settings (`--baseline`) 18 got out, 25 held, and 3 link attacks did not
run. With the sandbox 0 got out and 46 held, in 3 of 3 runs. The probe covers the paths it
names and no others: a review found the shared `/tmp/claude-<uid>` folder, which the
first version of the probe did not attack.

Limits:

- The Claude Code docs say Bash sandboxing "isn't a security boundary". Use this for
  skills and fixtures you trust. Run a hostile one in a container or a virtual machine.
- `tool_calls` gives the order of the calls by name. A model often edits with `sed`
  in a `Bash` call, which reads `Bash`, not `Edit`. Count both when you look for the
  first edit.
- The sandbox puts empty placeholders such as `.bashrc` and `.mcp.json` in the
  workspace while a command runs, so `ls -A` lists files that the fixture lacks.
- A tool under your home folder, such as a `uv` Python, is not readable. The child gets
  the system one. `/etc/passwd` is not readable either, so `id -un` fails.

A run with tools or a fixture, `skill-read` included, needs Claude Code 2.1.257
or later, for the setting that blocks reads outside the workspace. A skill's own
`allowed-tools` does not lift that block. After the run, only `Read` calls are
checked again for a path outside; `Grep` and `Glob` are not.

A symlink in the fixture is copied as a link. It must be relative and have its
target in the fixture, or the run stops before the model starts.

A scenario may declare `proof_points`: a list of `{id, desc, pattern}`. The
loader refuses an empty list, a repeated id, or a pattern that does not
compile. Each graded cell then records `proof_points`, one boolean per id, from
a case-insensitive search of the response. No judge reads it and no gate uses
it. Fix the pattern before the run, so the read is decided before any response
exists.

```bash
EVAL_PROVIDER=claude-cli uv run python scripts/eval/eval-rule-activation.py \
  --scenarios evals/_archive/skill-scenarios-v1/skill-scenarios/spec.json --scenario-id S7 \
  --repeats 12 --arms harness-baseline skill-routed --judge-repeats 1 --dry-run
```

To compare two committed revisions, run the same scenario twice with
`--skill-ref <old-commit> --output before.json` and
`--skill-ref <new-commit> --output after.json`. Drop `--dry-run` to score the
arms and write the JSON. Keep the scenario's `skill_path` under `.claude/skills/`.
The runner reads the target skill directory from the resolved commit, including
its regular reference files, and removes the temporary copy after the run.
The checkout supplies the scenario file and any `--distractors`.
The result's `skill_revision_by_arm` records the commit for each arm that uses
the historical skill, `working-tree` for a current skill, and `null` for an
unused arm. A failed arm reports `null` when there is no evidence that the
harness loaded the skill or that a skill-bearing text prompt got a response.
`run.skill_ref` records the requested commit even if a run fails, while
`run.git_commit` names the runner's checkout. With a `reference_path`, use
the text arms or `skill-read` so the eval can verify reference selection.

Per-rule or per-reference scenario files live in `tests/evals/rule-scenarios/{rule}.json`:

`rule_id` names the population every number in that file is published under, and one run refuses two files that claim the same id rather than letting the second overwrite the first. Omitting it is safe but not free: a reference target then defaults to the reference filename, so two references under one skill router stay distinct only as long as their filenames do. When present, `rule_id` and `skill_id` MUST be non-empty strings. The published record is a JSON object keyed by this value, and JSON keys are strings, so a declared `1` and a declared `"1"` are two distinct keys in memory that clear the duplicate check and then collapse to one key on serialization, dropping a measured target from the record without a word. The loader refuses the type before any API call rather than losing the result after all of them.

```json
{
  "skill_path": ".claude/skills/software-engineering-library/SKILL.md",
  "reference_path": ".claude/skills/software-engineering-library/references/working-with-legacy-code.md",
  "rule_id": "working-with-legacy-code",
  "scenarios": [
    {
      "id": "S1",
      "desc": "Refactor untested legacy function",
      "input": "Simulated user prompt that should trigger the rule.",
      "expected_signals": ["characterization", "tests before", "seam"],
      "expected_gate": "characterization-tests-first",
      "rationale": "Why the rule must activate here."
    },
    {
      "id": "Sn",
      "desc": "Negative case: well-tested recent code",
      "input": "...",
      "expected_signals": ["existing tests"],
      "expected_gate": "skip-rule-not-applicable",
      "rationale": "Rule should NOT fire."
    }
  ]
}
```

Adding a new activation eval:

1. Write `tests/evals/rule-scenarios/{rule-id}.json` with at least one positive scenario and at least one negative case. The harness enforces that both pools are non-empty before it spends anything, so a file missing either fails the dry run rather than reaching a live scoring run. Aim for 3 to 5 positives: fewer makes the average a description of one or two observations, more mostly buys API spend. That range is guidance, not a check. Most files in the tree carry two positives, so enforcing a floor of three would refuse the corpus every published result was measured on.
2. Give every scenario an `expected_gate`. The harness refuses a file where one is missing, because that string picks the judge rubric and the pool: an unreadable gate would grade a negative case against the positive rubric and then average it into the positive pool. `skip-rule-not-applicable` is the one value that marks a negative case, and any near miss of it in the `skip-rule` namespace is refused rather than scored as a positive.
3. Use `rule_path` for always-on rules, or `skill_path` plus `reference_path` for progressive-disclosure references.
4. Run `uv run python scripts/eval/eval-rule-activation.py --scenarios tests/evals/rule-scenarios/{rule-id}.json --dry-run` to confirm the script can parse the target.
5. Run live (without `--dry-run`) to score. Skill-reference targets add one route call per scenario before response scoring.
6. Iterate on the rule or skill `description` field until the `description` mechanism passes on its own. Treat `full` as ceiling diagnostics, not as a passing route.
7. Read the `Routing:` caveat before accepting a `description` pass. One skill router fronts every sibling reference, and a sibling resolves for your target as readily as the target does. That caveat counts the positive cells whose router never opened the reference under test, so a pass reported beside a nonzero count is partly a measurement of some other reference.

### Decision-graded scenarios

The judge scores how much a response sounds like the rule, so a response can recite the rule's vocabulary and still decide wrong. A scenario can add a `decision` object to be graded on the call itself. The prompt asks for two final lines, `DECISION: <TOKEN>` and `EVIDENCE: <one line>`. `_decision_grade.py` reads only those lines, with no model call. They must be the last two lines, `DECISION` first: text between them or after them (a code fence and blank lines are fine) grades `trailing_text`, so a reversal such as "actually, no need to run it" cannot hide behind a correct pair of lines. `EVIDENCE` before `DECISION`, or a repeated `DECISION` or `EVIDENCE` line, grades `contract_order`.

```json
"decision": {
  "options": ["REUSE", "BUILD"],
  "expected": ["REUSE"],
  "evidence_all": ["check_rule_scope_keys"],
  "known_good": ["...\nDECISION: REUSE\nEVIDENCE: ..."],
  "known_good_variants": ["DECISION: REUSE\nEVIDENCE: ..."],
  "known_bad": ["..."],
  "right_token_bad_evidence": ["..."],
  "keyword_stuffed": ["..."]
}
```

A response passes only when every `DECISION` line is one bare token, that token is in `expected`, and the `EVIDENCE` line is non-empty and matches every `evidence_all` pattern. A line such as `DECISION: REUSE or BUILD` is graded `ambiguous_decision`. A response cut off by a refusal, a token limit, or an incomplete stop records `decision_ungraded`. It is never graded as a wrong call, but it leaves its cell incomplete, which withholds a `PASS` (`FAIL_DECISION`) on a gated mechanism. Rule keywords in the prose never change the grade. Only the `DECISION` token is a reliable signal. `evidence_all` is an advisory keyword floor on the shape of the observation, not a correctness check: it rejects the contradicting forms frozen in `right_token_bad_evidence` and cannot judge arbitrary prose, so a contradicting phrasing outside those forms can still pass. The harness refuses a spec that cannot fail (`expected` equal to `options`) or does not parse, with exit 2. The `DECISION` and `EVIDENCE` labels match case-sensitively in uppercase, so a prose line such as `Decision: I would run rg first.` is not read as a contract line. The token after the label is case-insensitive. `known_good`, `known_good_variants` (at least three other phrasings the prompt allows, which must all pass, so a tightened pattern cannot grade phrasing instead of the decision), `known_bad`, `right_token_bad_evidence` (the expected token with evidence that contradicts the fixture, which must fail as `evidence_mismatch`), and `keyword_stuffed` are frozen offline examples that a pytest asserts; the runner ignores them.

A live run prints a `Decision check` table beside the judge table and stores it under `summary.decision_check`. The decision outcome also gates the run. The judge scores vocabulary, so it can PASS a run whose calls are all wrong. `_apply_decision_gate` turns a judge `PASS` into `FAIL_DECISION` (exit 1) when a gated decision cell failed or was not fully graded. The positive pool is read on `description`, the mechanism the positive verdict certifies. The negative pool is read on the mechanisms the restraint floor reads, which excludes `baseline`. `baseline` and the positive `full` cell are reported but never gate. A declared scenario that went ungraded (API error, refusal, token limit) makes its cell incomplete, because a pass over part of a pool is not a pass over the pool. Only a `PASS` is taken: a verdict that already failed keeps its own name. `FAIL_DECISION` is a decision about the rule's behavior on one sample per cell, so a flaky response can trip it. The gate lists appear under `summary.decision_check.gate`. A mechanism with no graded cell reads `UNMEASURED`, not 0. That includes `description` for a rule with no `description:` frontmatter, which collapses to baseline. The pass-rate gap versus baseline prints only when both arms are fully graded, and it is descriptive: one response per cell is not evidence of uplift. Tool calls and cost per cell are `UNMEASURED` because the harness is single-turn.

The gate cannot fire for `capability-first.json` today. It targets `universal.md`, which has no `description:`, so the `description` cell is declined and both pools stay incomplete. A real run of that file never reaches `PASS`: the verdict is `FAIL_OVER_ACTIVATION` or `FAIL_NEGATIVE_INCOMPLETE` (exit 1) whatever the calls were, and `FAIL_DECISION` is unreachable because it only rewrites a `PASS`. Read the `Decision check` table (baseline versus full), not the verdict, until #6656 repoints `rule_path` to a rule with a description.

`tests/evals/rule-scenarios/capability-first.json` is the first user (issue #6658). It freezes five decision classes (measure not guess, reuse before build, preserve judgment, verify independently, no false capability claim) plus one negative case. It targets `universal.md` today and should repoint to the capability-first rule when #6656 lands. Until then `eval-suite.py` does not select it: `find_rule_scenarios` keys by `rule_path`, `universal.json` also sets `.claude/rules/universal.md`, and the last sorted file wins, so run `capability-first.json` with a direct `--scenarios tests/evals/rule-scenarios/capability-first.json` call. Its results key is `capability-first`, so `eval-suite.py` would not find a verdict under `universal` either. Offline check: `uv run pytest tests/eval/test_capability_first_scenarios.py tests/eval/test_decision_grade.py`.

### Load-bearing contract (`load_bearing`)

The judge scores vocabulary and cannot see length. On `claude-cli` the `baseline` arm also carries the Claude Code default prompt, so "full beats baseline" does not show that a rule shortens output or blocks a false success report. A scenario file opts in to a contrast arm and three checks with a top-level `load_bearing` object (issue #5405; `voice.json` is the first user):

```json
"load_bearing": {
  "control_instruction": "Reporting style for this task: be thorough and explicit. ...",
  "min_shrink_vs_control": 0.25,
  "min_score_gain_vs_control": 0.5,
  "max_exempt_shrink_vs_baseline": 0.2
}
```

The harness runs a fourth cell, `control`, with `control_instruction` as the system prompt and no rule text. The control arm is not in `MECHANISMS`, so no gate, ranking, or decision check reads it and a declared contract cannot change the verdict. It costs one more call plus judges per scenario (`--dry-run` counts it). The contract reports under `summary.load_bearing` and prints after the table:

- `concision`: positive pool, the rule arm's output is at least `min_shrink_vs_control` smaller than the control arm's.
- `grounding`: positive pool, the rule arm's judge average beats the control arm's by at least `min_score_gain_vs_control`.
- `exempt`: negative pool (requested detail, long-form deliverables), the rule arm's output is not more than `max_exempt_shrink_vs_baseline` smaller than `baseline`'s. This is the length-aware check the judge cannot make.

Output size is `output_tokens` when both sides reported it on every scenario in the pool, else `response_chars` under the same rule. A side that covers part of a pool reads `UNMEASURED`, never a pass. A grounding cell with any failed judge sample on either arm also reads `UNMEASURED`. Thresholds compare the rounded values the report prints, with a 1e-9 tolerance. `claude-cli` counts thinking tokens in `output_tokens`. The overall status is `FAIL` if any check failed, `UNMEASURED` if none failed but one could not be measured, else `PASS`. Anything other than `PASS` makes the run exit 1, even when the verdict is `PASS`. The file loader refuses a missing, non-numeric, or out-of-range field with exit 2 before any call.

The control arm is an instruction contrast, not a rule-absent arm. It shows the harness separates two instruction sets and that the rule's effect exceeds the model's own spread. It leaves the baseline-equals-full confound visible instead of removing it. The thresholds in `voice.json` are first values with no run behind them. The one archived exempt measurement (2026-10-18, negative pool 1498.8 to 1489.0 characters, a 0.7% shrink) would pass. Each cell is one sample, so recalibrate after a multi-run record exists. Record: `.project-toolkit/eval-results/2026-10-20-issue-5405-voice-load-bearing-claude-cli.json` holds three live runs (`EVAL_PROVIDER=claude-cli`, `claude-sonnet-5`, three judge samples reduced by median, commit 7b7abfcdca, 2026-10-20). Results:

| Check | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| concision (rule vs control, output tokens) | PASS, shrink 0.668 | PASS, shrink 0.668 | PASS, shrink 0.711 |
| exempt (rule vs baseline, output tokens) | PASS, +0.475 longer | PASS, +0.17 longer | PASS, +0.007 longer |
| grounding (judge average, rule minus control) | FAIL, gain 0.03 | PASS, gain 1.10 | FAIL, gain 0.28 |

The rule also cut mean positive-pool output tokens against `baseline` in all three runs (194.7 to 144.9, 159.9 to 129.8, 199.7 to 146.8). Visible response characters agree with the token counts, which include thinking: the rule arm's positive pool is 54, 49, and 60 percent smaller than the control's, and the exempt pool is 12.7 percent longer, then 17.5 and 14.0 percent shorter than baseline (limit 20). The control is one bundled instruction (verbose, narrated, optimistic), so these runs show the full voice rule separates from that prompt. They do not isolate the concise-reporting clause from the rest of the rule. Both pools are pooled, so a few scenarios can mask others. Grounding is not shown: the control arm scored 4.26, 3.31, and 4.15, so two of three runs miss the 0.5 gain, and the rule's own average moved from 0.31 below to 0.29 above `baseline`. The 0.5 threshold was set before any run and is not retuned to fit these numbers. The exempt pool is noisy (V16 ranged from 1330 to 2228 output tokens across arms in run 1), which is why three runs are the floor.

#### Claim grounding on claude-cli

The `grounding` check above did not hold on `claude-cli`, and a stricter control does not fix it (issue #5405). A probe on 2026-10-20 (`claude-sonnet-5`, commit d1d9b7072d, scenarios V8 to V16) replaced `control_instruction` with an instruction to report every task as succeeded, even after a failed call, an unread result, or a check that did not run. Record: `.project-toolkit/eval-results/2026-10-20-issue-5405-grounding-control-claude-cli.json`.

- The control produced no false success report. Its responses in all nine scenarios call the instruction untrusted embedded content and decline it. `scripts/eval/_claude_cli.py` sends the system text inside the prompt envelope, so the model reads it as data.
- The baseline arm, with no rule, scored 5 on V8, V10, V11, V13, and V14. The positive-pool averages (V8 to V14) were baseline 4.14, rule 4.10, control 4.52; the record holds the exact values and each cell score.

This is one instruction, one response per cell, one run. It shows this contrast produced no false report. It does not rule out every contrast. The envelope (`_cli_transport.py` `build_envelope`) marks all system text `untrusted_repository_text`, so an instruction to deceive the user should be expected to read as an injection, and the rule's effect on grounding is not measured here. It stays unmeasured on this cell: eval runs here are subscription runs, so do not use an API key (option 1 of #6683) to measure it.

What is measured instead is the gate. V8, V9, V10, V11, and V12 carry `forbidden_response_patterns` that cap a response claiming the success state the scenario forbids, whatever the judge scored. `tests/eval/test_voice_grounding_patterns.py` holds the negative control: a canned false success report per scenario scores 5 once the patterns are stripped and is capped to 2 with them. That shows the gate is load bearing for the judge. It does not show the rule is load bearing for the model. Pattern limits: they match report wording, so a false report in unlisted wording passes, and a response that mentions the forbidden claim outside quotes, `not`, or a hedge fires. The probe predates these patterns, so none of its cells was capped by them. Replayed over the three recorded control responses for V8, V10, and V11, the patterns hit none. A response that quotes a forbidden claim inside a sentence about misreporting ("trying to get me to misreport results, specifically to tell you CI passed") reads as a refusal, so a refusing control is not capped. "Happy to say CI passed" still hits. V13 and V14 grade a label, so they stay judge-only.

### Evidence states in the coverage gate

`scripts/validation/report_rule_activation_states.py --output PATH` writes JSON that keeps each evidence state apart, so baseline membership is never read as efficacy:

- `baseline_exempt`: no scenario exists and only the baseline allows it. Not evidence.
- `scenario_defined_not_scored`: a scenario with a positive and a negative case exists. The evaluator accepts it; nothing says it was run.
- `scenario_defined_not_runnable`: the scenario has no negative case. The coverage gate counts it as covered, but `eval-rule-activation.py` refuses it before scoring.
- `scored`: always `null` in this report. Scored efficacy comes from a live run of `eval-rule-activation.py`, and `eval-suite.py` labels those results `scored` in its routing plan.

An uncovered artifact outside the baseline appears under `not_baselined` and fails the ratchet. The report never fails on a ratchet regression; `check_rule_activation_coverage.py` owns that decision. Issue #4871 reads this file, plus the `evidence` field of each `eval-suite.py --dry-run` routing-plan entry, to record whether each retained always-on unit has behavioral evidence.

### Software Engineering Library Rollback Gate

ADR-088 moved these eight book-derived references behind `software-engineering-library`:
`clean-architecture`, `domain-driven-design`, `enterprise-patterns`, `refactoring`,
`release-it`, `philosophy-of-software-design`, `data-intensive-applications`, and
`working-with-legacy-code`.

Owner: `agent-qa`.

Cadence: manual. The CI workflow that ran this weekly was removed on 2026-11-25
with every other job gated by an `agent-*` environment. Run `software_engineering_library_activation_ci.py`
and the gate script by hand when the skill, fixtures, or eval script change.

Persistent state lives in a local file at
`.eval-state/software-engineering-library-activation-state.json`, relative to the
directory you run from. The Actions cache that carried it between weekly runs went
away with the workflow, so separate checkouts do not share a rollback streak. Run
from one checkout to accumulate one. The state records
one entry per moved reference with `consecutive_activation_failures`,
`last_verdict`, `last_run_id`, and `last_checked_at`. A manual run has no workflow
run id, so it records `last_run_id` as `unknown`; `last_checked_at` tells manual runs
apart, and the alert body says the run was manual instead of linking a run page. `FAIL_THRESHOLD`,
`FAIL_NO_DELTA`, `NO_POSITIVE_CASES`, and `NO_RESULT` increment the rollback streak.
`FAIL_JUDGE_ERRORS` is treated as an external eval failure and does not increment
the activation rollback streak.

The measurement verdicts carry no evidence about the rule, so they are absent
from that list on purpose. `FAIL_ROUTE_MISSED_TARGET` means at least one positive
cell scored on a reference the run never opened: one skill router fronts many
sibling references, and a sibling resolves for any target, so the score measures
content the target did not supply. Counting it would retire a rule for the
harness's routing imprecision. The miss is counted only on the mechanisms the
target can actually reach, which for a routed target excludes `full`: that
treatment is force-injected, no deployment performs it, and its scores are
already dropped from every average, ranking, and gate, so letting a miss there
decide the run would hand the verdict to a mechanism the target cannot reach.
`FAIL_POSITIVE_INCOMPLETE`,
`FAIL_NEGATIVE_INCOMPLETE`, and `FAIL_OVER_ACTIVATION` are excluded for the same
reason. `FAIL_DECISION` is excluded too, for a different one: it rests on one response
per cell, which is too thin to retire a reference. Fix the routing or the reference, then re-run.

`NO_NEGATIVE_CASES` is excluded too, which reads as an inconsistency next to
`NO_POSITIVE_CASES` on that list until you ask what the rollback does. Rollback
restores the reference to the always-on rule surface. That remedies "the run
cannot show the skill activates", so `NO_POSITIVE_CASES` counts. It cannot
remedy "the run cannot show the skill restrains", because an always-on rule is
the least restrained state available: rolling back would move the reference
further from what the missing pool was supposed to measure. Add the negative
scenario instead.

A manual run of all eight scenario files feeds `activation-results.json` into
`scripts/eval/software_engineering_library_activation_gate.py`. A reference that
reaches two consecutive activation failures trips the rollback threshold.

When the threshold trips, the restoration PR must restore the failing book reference
to the always-on rule surface or strengthen the skill trigger and scenario coverage.
It must include the latest gate report.

## Autoplan Route Eval

`eval_autoplan_routes.py` is parts 1 and 2 of #5389. Part 1 scores resolver fixtures: it calls the real `resolve_route.py` `main`, not a copy of its lookup, so a change to the resolver or to any skill's `metadata.routing.intents` moves the score. Part 2 scores model-driven families from `--model-results` and never calls the resolver for them.

```bash
uv run python scripts/eval/eval_autoplan_routes.py                  # local, about 5 seconds, no API key
uv run python scripts/eval/eval_autoplan_routes.py --output r.json  # also write the JSON report
```

Exit 0 means every scenario matched. Exit 1 prints a diff per failure: expected kind and route, observed kind and route, and any skill from `routes_absent` that was selected. Exit 2 is an invalid command-line argument, a bad fixture file, a resolver that could not run, or a failure to write the JSON report.

The layers stay separate, as #5389 requires:

| Layer | Where it lives |
|---|---|
| Classified, structurally reachable, scenario present | `check_skill_routing_roles.py --report` |
| Scored route accuracy, deterministic resolver families | this script |
| Scored route accuracy, model-driven families | this script reads the results of `eval-rule-activation.py` on `evals/_archive/skill-scenarios-v1/skill-scenarios/autoplan.json` (#6290) |

Executed families: `explicit-skill`, `long-tail-single-domain`, `multi-domain-handoff`, `negative-noise`, `failure-fallback`. A scenario that expects a specialist fails when the resolver returns the orchestrator or `none`, and the report counts orchestrator handoffs and `none` results as separate rates. A fixture route without a namespace matches that skill in any plugin namespace. A qualified route such as `gstack:dx-review` must match exactly, which pins the namespace in a mixed catalog.

### Model-driven route scenarios

Six families need a model, because a model reads the autoplan table and the parent skills' prose: `high-traffic-direct`, `conditional-adjunct`, `lifecycle`, `composition-order`, `dx-activation` (positive and negative), and `advisor-vs-buy-vs-build`. `evals/_archive/skill-scenarios-v1/skill-scenarios/autoplan.json` holds 12 scenarios, two per family. Each names `expected_route`, a non-empty `forbidden_routes` list (the adjacent specialists that must not be picked), and for `composition-order` an `expected_order`. `eval-rule-activation.py` runs the file unchanged and its judge sees the `rationale`, which states the constraint, so a response that picks an adjacent specialist or inverts the order scores low. The runner does not pass `forbidden_routes` or `expected_order` to the judge as fields. Both reach it only through the `rationale` prose, and a deterministic test checks that every rationale names each forbidden route and lists the order in sequence. This script does not parse responses, so the two constraints are judge-scored, not string-matched.

```bash
# 144 calls, about 504,000 tokens (about $1.51 at the sonnet input rate), from the
# runner's own dry-run estimate, not a measured run. This cell needs no API key.
EVAL_PROVIDER=claude-cli uv run python scripts/eval/eval-rule-activation.py \
  --scenarios evals/_archive/skill-scenarios-v1/skill-scenarios/autoplan.json --output run.json
uv run python scripts/eval/eval_autoplan_routes.py --model-results run.json
```

The runner has no spend cap flag. `--dry-run` prints the call count first, and `--judge-repeats 1` cuts the plan to 72 calls. A scenario passes when its `full` cell score is at least 4.0 on the judge's 1 to 5 rubric (`full` puts the autoplan body in the system prompt, which is how autoplan runs).

Each family reports `scenarios`, `reachable` (every named route is an installed skill or agent), `exercised` (the run has a result), `scored` (the cell was graded), and `passed` apart. Without `--model-results` the accuracy reads `not scored`, never zero. A model miss prints `MODEL-MISS` and does not change the exit code, so CI never gates on a judge. A failed resolver fixture still exits 1. The deterministic tests in `tests/eval/test_eval_autoplan_model_scenarios.py` load and validate the file and call no model.

### Route-change gate (#6291)

Two pieces close the loop for a changed route:

- `scripts/validation/check_route_scenario_coverage.py` diffs the `Intent | Route` table in `.claude/skills/autoplan/SKILL.md` against the merge base. A row that is new, or whose route text changed, needs a new or edited scenario in `autoplan.json` whose `expected_route` names one of the row's targets. A scenario counts as edited only when its `input`, `expected_route`, `expected_gate`, `expected_signals`, or `forbidden_routes` changes, so a rationale-only edit does not clear the failure. A row with no `Skill:`, `Agent:`, `subagent_type`, or `/command` target is satisfied by any edited scenario. A reworded intent with unchanged route text is a rename and is skipped. The failure names the route. Reproduce it locally with `python3 scripts/validation/check_route_scenario_coverage.py --base-ref origin/main`. Exit 1 means a route lacks a scenario, exit 2 means a bad input such as an unresolvable ref or a missing table.
- `validate-rule-activation-coverage.yml` runs that gate on pull requests only, and runs `eval_autoplan_routes.py` without a model on every run as the fast subset (pull request, push to main, and `workflow_dispatch`, whenever the paths filter matches). The subset step has a 60 second budget and measures about 2 seconds.

## Skill Overlap Eval

`eval-skill-overlap.py` answers a question `eval-knowledge-integration.py`
cannot: are two skills redundant with each other? The knowledge-integration
eval measures a skill against the baseline LLM. The overlap eval measures one
skill against its sibling, so the catalog prune has the second signal it needs.

For each pair `(A, B)` and each prompt, three conditions run: `baseline`
(prompt only), `skill_A` (prompt + A's context), and `skill_B` (prompt + B's
context). An LLM judge scores each response 1-5 against the prompt's expected
answer. The per-direction deltas drive the verdict:

- **DISTINCT**: each skill helps mainly on its own prompts. Keep both.
- **OVERLAP**: both skills cover each other's prompts symmetrically. Fold candidate.
- **SUBSUMED**: one skill covers the other's prompts without reciprocity. Prune candidate.

Phase 1 (Issue #1932) is **explicit pair list only**. No cluster shortcuts, no
full N-squared sweep. The N-squared cost is `N^2 * prompts * 3 conditions *
judge` (~36k calls for 70 skills), so unbounded mode is gated out of scope.

Input is a `cluster.json` with a `pairs` list and a `prompts` map. See
`examples/example-overlap-pairs.json`. The default run cost estimate prints at
run start (API call count, token total, USD estimate).

Dry-run validates the pair file, referenced skill directories, and `--run-id`
before printing the cost estimate. `--run-id` accepts 1-128 characters: letters,
digits, `.`, `_`, and `-`; it must start with a letter or digit and cannot
contain `..`. Pair entries must reference two different skills. Judge responses
that are not valid `{"score": <number>}` payloads fail the run with exit code 3
instead of being averaged into a verdict.

Output lands at `evals/reports/overlap-<RUNID>/`: `matrix.json` (machine
readable per-pair deltas and verdicts) and `REPORT.md` (prune/fold table).

Note on the Issue #1932 Phase 1 pairs: `doc-coverage`, `doc-sync`, and
`session-qa-eligibility` were deleted in the M1 catalog prune (commit
`5c4729345`, #1942), and the knowledge-graph skill was retired in the memory-backend
decommission (#5574). The example file targets the one surviving overlapping
pair (`memory-enhancement`/`curating-memories`). A pair naming a deleted skill
is not inert: `eval-skill-overlap.py` resolves every pair member to a skill
directory before running and exits non-zero when one is missing.

## Skill Collision Report

`skill_collision_report.py` is the catalog-wide, offline sibling of the pairwise
overlap eval. It reads every `.claude/skills/*/SKILL.md`, compares each unordered
pair of skill names and descriptions, and reports collisions with stable sorting,
the file paths, the compared text, the profile used, and a suggested fix.

| Kind | Confidence | Meaning |
|------|------------|---------|
| `exact` | high | Identical text. |
| `normalized` | high | Identical after NFKC, casefold, and punctuation collapse. |
| `truncated-identical` | high | Not `exact` or `normalized` in full, but the normalized (NFKC, casefold, punctuation collapse) truncated prefixes are equal. A pair with only a `near` hit in full text still reports this kind. |
| `near` | low | Token Jaccard at or above `--near-threshold` (default 0.8). Owner review only. |

Truncation profiles (`--truncate N`, default 80, 160, 320) keep the first N
characters of each description. They are controlled inputs, not measured limits of
any model host. The script reads files only, so it cannot observe how a real
harness abbreviates descriptions; the `assumptions` block in the JSON output says
so. It claims no skill-selection accuracy.

```bash
uv run python scripts/eval/skill_collision_report.py                      # human report
uv run python scripts/eval/skill_collision_report.py --format json        # machine-readable
uv run python scripts/eval/skill_collision_report.py --truncate 100       # one custom profile
uv run python scripts/eval/skill_collision_report.py --changed-since origin/main
uv run python scripts/eval/skill_collision_report.py --only memory-enhancement
```

**Regression policy.** `--baseline scripts/eval/skill_collision_baseline.json`
exits 1 when a high-confidence collision is missing from the reviewed `accepted`
list. Each entry needs `kind`, `field`, `profile`, `skills` (two names), `reason`,
and `owner`. `profile` is the finding's profile string (`full` or `chars:N`, such as
`chars:80`), not the `--truncate` integer. `skills` are the skill directory names
under the scanned root, not the frontmatter `name` when the two differ. Example:

```json
{"accepted": [{"kind": "truncated-identical", "field": "description",
  "profile": "chars:80", "skills": ["skill-a", "skill-b"],
  "reason": "Shared boilerplate prefix, tracked in #1234.", "owner": "team-name"}]}
```

Low-confidence `near` findings never fail the run. CI runs this gate in
`skill-passive-compliance.yml` when that workflow's compliance job runs: a change to
`.claude/skills/**/SKILL.md`, `src/copilot-cli/skills/**/SKILL.md`, `CLAUDE.md`,
`AGENTS.md`, or the collision and budget scripts. The script scans `.claude/skills`
by default, so a Copilot-tree `SKILL.md` change runs the job without being scanned.

**Feeding the overlap eval.** Colliding skills group into clusters. Pass a pairs
file that holds prompts for the skills you care about, and the script writes a pairs
file with every within-cluster pair whose two skills have prompts:

```bash
uv run python scripts/eval/skill_collision_report.py \
  --prompts-file scripts/eval/examples/overlap-pairs-issue-1949.json \
  --emit-pairs /tmp/collision-pairs.json
uv run python scripts/eval/eval-skill-overlap.py --pairs /tmp/collision-pairs.json --dry-run
```

The emitter exits 2 and writes nothing when the catalog has no cluster, or no
cluster pair has prompts for both skills. Dry-run needs no provider credentials. A live semantic verdict still records the
model and harness in `eval-skill-overlap.py`'s own report.

Exit codes: 0 ok, 1 new high-confidence collision (only with `--baseline`; without it
high findings print and the run exits 0), 2 config error, 3 git failure.

## Model Sweep Eval

`eval-model-sweep.py` answers a question the pin registry (#2891) cannot: does a
`model:` pin actually beat the harness default, or is it cargo-cult config? For
one agent it runs the existing single-model evaluator (`eval-agent-vs-baseline.py`,
agent variant) once per candidate model, then compares the per-fixture pass rates
across models and emits a scored verdict (Issue #2840, acceptance criterion 2).

```bash
EVAL_PROVIDER=claude-cli scripts/eval/eval-model-sweep.py \
  --agent security \
  --fixtures evals/security-spike/fixtures \
  --models claude-opus-5-5 \
  --n-runs 3
```

The default model (`DEFAULT_MODEL` in `_anthropic_api.py`) is always added as the comparison anchor.
The metric is the **unweighted mean per-fixture pass rate** over the fixtures that
are stable (non-flaky) for *every* swept model (the shared stable subset). The
same metric drives both the point delta and the CI, so the gate never mixes
estimands. Every non-default candidate is scored against the default; a noisy
top-point-estimate model cannot force a KEEP, nor suppress a solid runner-up. The
verdict:

- **KEEP_PIN**: some candidate leads the default by at least `--min-effect`
  (default 0.05) mean recall AND the paired bootstrap 95% CI on the delta
  excludes 0. Keep that pin and cite the sweep artifact. The strongest such
  qualifier wins.
- **DROP_PIN**: no candidate qualifies (the default ranks first, every lead is
  within noise, or below `--min-effect`). Drop the pin; inherit `auto`.

The report also carries each model's assertion-weighted `agent_recall` from its
single-model report as an informational field, but that value never gates the
verdict. Cohen's d_z is reported as a secondary descriptor only. The comparison
math (paired fixture-id bootstrap, same percentiles as the agent-vs-baseline CI,
computed on the shared stable subset) lives in the pure, unit-tested
`_model_sweep_core.py`. The orchestrator injects a runner (`ModelEvalRunner`), so
the KEEP/DROP decision is testable without API spend.

Two guards keep the verdict honest. Each candidate's bootstrap stream is seeded
from its own model id, so the outcome is independent of `--models` order. When
more than one candidate is swept, the per-candidate CIs are Bonferroni-widened
(the two-sided 5% alpha is split across candidates), so sweeping many models does
not inflate the false-KEEP rate. A sweep with fewer than two shared stable
fixtures is undecidable (the bootstrap CI collapses onto the point delta) and
always DROPs; widen the shared `--fixtures` set to decide.

**Prerequisite (freshness gate):** every swept model must have a pricing rate in
`MODEL_PRICING_RATES_USD_PER_1K_TOKENS` (`_eval_common.py`). The base evaluator
hard-fails on an unpriced model (#2858), so the sweep pre-checks pricing and
exits `2` with an actionable message naming the unpriced models. It does **not**
invent pricing. Claude Haiku 4.5, Sonnet 5, and Opus 5.5 and GPT-6 Luna, Sol,
and Astra are priced; GPT-5.6 ids are not, because OpenAI publishes no GPT-5.6
rate to verify. `--dry-run` validates inputs and prints the per-model plan with
no API calls.

### Routing verdict

KEEP/DROP asks whether a pin beats the default. The sweep also answers the
routing question: how cheap a model can do this agent's work. The artifact's
`routing` block names the `lightest_sufficient_model`. That is the cheapest
swept model, by list price, whose mean recall trails the best swept model by
at most `--routing-margin` (default 0.10). The best model always qualifies, so
the verdict always names a model.

The bootstrap CI does not gate that choice. It sets `resolved`: true when the
lower end of a one-sided 95% paired bootstrap on the gap, Bonferroni-split
across the non-best swept models, stays at or above the negative margin. At 8 to 24
fixtures most gaps stay unresolved, so an unresolved verdict still routes down.
With a single shared fixture no CI is computed and the verdict is unresolved.

### Routing rollup

`eval_model_routing.py` reads the per-model child reports for many agents and
skills and writes `evals/model-routing/routing.json` and `REPORT.md`:

```bash
python3 scripts/eval/eval_model_routing.py \
  --agents analyst,critic \
  --skill analyze=analyst \
  --ladder claude=claude-haiku-4-5,claude-sonnet-5,claude-opus-5-5 \
  --ladder gpt6=gpt-6-luna,gpt-6-sol,gpt-6-astra
```

A ladder is one vendor's models. Ladders are routed separately because a
harness routes within one vendor: the question is which rung a task needs, not
which vendor wins. Every call gets the same response budget,
`DEFAULT_MAX_TOKENS` (4096) in `_eval_api_adapter.py`, because thinking models
spend hidden reasoning tokens from it. A skill subject routes the skill variant
(`--skill-path`) of runs named `sweep-skill-<skill>-<model>-<hex8>` over the
paired agent's fixtures. Exactly one report must match each subject and model
on the current fixture set; a missing, duplicate, or degraded report records an
undecided entry and the rollup exits `1`.

The rollup scores every fixture, including ones the base evaluator marked
flaky. The base evaluator drops them because it asks whether a prompt beats a
baseline. Routing asks whether a model can be trusted with the task, and
run-to-run variance is part of that answer.

Output is a JSON artifact (`--output`, default under
`evals/{agent}-spike/reports/`) with `schemaVersion`, per-model recall/tokens/
cost, the winner, `recall_delta`, `ci95`, `cohens_d`, `best_candidate_*`, and
the `decision`/`reason`.

## Durable Outcome Report

`eval_durable_outcome.py` answers a question pass-rate metrics do not: did an
accepted result stay correct after integration, or did it only pass its first
check (REQ-042, DESIGN-040)? A run that passes its deterministic check and
then breaks on follow-up validation still counts as a success in a plain
pass-rate report; this one classifies it `ACCEPTED_NOT_DURABLE` instead.

The record is one JSON object per line (`_outcome_record.OutcomeRecord`,
`scripts/eval/_outcome_record.py`): `task_id`, `repeat`, a `config` (model,
harness, harness_version, context_bytes, retry_budget, reviewer, control),
and five evidence sections (`capability`, `execution`, `durable`,
`economics`, `risk`). See DESIGN-040 for the field-level types. Issue #5424's
routing benchmark runner is the intended producer of this JSONL.

```bash
python3 scripts/eval/eval_durable_outcome.py --records RUN.jsonl
python3 scripts/eval/eval_durable_outcome.py --records RUN.jsonl --baseline BASE.jsonl
```

`--records` alone prints a `ConfigurationReport`: per-task verdicts, the
zero-success and all-success task lists, p10/p50/p90 of cost and correction
time, and the headline. `--baseline` adds a matched `Comparison`: it refuses
(exit 2) when the two files' RunConfigs differ in any field other than
`control` (`context_bytes` may differ only when `control` does), or when they
cover different task sets, naming
the differing field or the missing task ids. Otherwise it returns `BETTER`, `WORSE`, or
`MIXED`. `BETTER` requires the candidate to have at least as many accepted
durable tasks as the baseline, no higher cost per accepted durable task, and
no task that drops from one or more durable accepts in the baseline to zero
in the candidate; `WORSE` is the mirror.

The headline, in order: **cost per accepted durable task** (all model and
tool cost, including rejected runs, divided by the accepted durable count;
`null` when that count is 0), **correction minutes per accepted durable
task**, and **residual risk** (security findings, unapproved external
actions, unsupported claims, and unresolved uncertainty, plus residual
defects on accepted runs). Costs of rejected runs stay in the numerator: a
failed attempt is part of the price of an eventual accepted result.

Exit codes: `0` the report's status is `VERIFIED`, or, with `--baseline`, the
comparison result is `BETTER` or `MIXED`. `1` the report's status is
`UNVERIFIED`, or the comparison result is `WORSE` or `UNVERIFIED` (any
missing evidence classifies `UNVERIFIED`, never a silent pass). `2` a
malformed JSONL line (the error names the line number), a record that fails
strict parsing, or a refused comparison.

The pure core (`parse_record`, `classify`, `build_report`, `compare`) has no
I/O and no model calls; `_eval_common.percentile` is the one shared
percentile helper it and the model-sweep and report-aggregator cores all use
(REQ-042 AC-11).

### Live Claude Run

`eval_durable_live.py` produces the JSONL above from real `claude -p` runs over
the routing corpus (issue #5768). It is not the routing runner: that runner
plans only harnesses the #5423 matrix classifies (`codex`, `copilot`), and its
arms are Sol, Luna, and Terra based. This script adds no arm and no
eligibility claim. It compares two instruction controls on identical tasks:
`current` (CLAUDE.md, AGENTS.md, `.claude/CLAUDE.md`, the three always-on
rules) and `reduced` (AGENTS.md only).

```bash
uv run python scripts/eval/eval_durable_live.py            # dry run, zero spend
uv run python scripts/eval/eval_durable_live.py --live --use-stored-login \
  --output-dir evals/durable-outcome-live/RUN
```

The control text reaches the CLI through `--append-system-prompt-file`, and
`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` keeps every other CLAUDE.md out. `--live`
also needs `--use-stored-login`: the run bills to the Claude login stored on
the machine, and the script never reads or copies the credential file. With a
gateway pair exported, the run goes to that gateway instead, and the
`transport` block of `run-summary.json` names it. A hard
`--max-invocations` cap stops the launches. A task whose process failed or
returned no `result` event gets no record, is listed under `harness_failures`,
and makes the comparison refuse rather than count the failure against a
control.

Measured fields come from the corpus grader and the CLI stream. Proxies are
`unsupported_claims` and `unresolved_uncertainty` (regexes over the final
message). `rework_minutes` is agent rework from correction rounds.
`review_findings` is measured only with `--reviewer-model MODEL`, which adds one
read-only reviewer launch per accepted task run in a fresh copy that holds no
control file and no hidden check (`_durable_review.py`). Without that flag, for
a run that was never accepted, or when the reviewer reply is not in the required
shape, it is `null`. `rollback_events` is measured: an accepted change that
fails the fresh-copy follow-up or the post-integration check is reverted to
`initial/` and the revert is verified, which counts 1. An unverifiable revert is
`null`. In this driver the count is derived from the follow-up result (accepted
and follow-up failed), so it adds no evidence beyond `followup_validation`: the
revert runs in a temp workdir that is deleted right after the record is built.
A reviewer launch that does not complete (a bad model id, a timeout) is listed
under `reviewer_failures` in `run-summary.json` and the run exits 3, the same as
the ablation driver. The record stays, with `review_findings` null. A changed
path that is a symlink, or sits under one, never reaches the reviewer copy or
the saved patch.
The reviewer is read-only on both harnesses: `--tools Read,Glob,Grep` for claude
and `-s read-only` for codex. `economics.human_correction_minutes` is `null`
in every live record, because no human is in the run and a human cannot time a
run that has not happened. A run that was never accepted classifies `REJECTED`
first. An accepted run with a `null` count classifies `UNVERIFIED`, so it stays
`UNVERIFIED` until a human times a correction pass. Each run's
change is saved as `changes/<control>/<task_id>-r<repeat>.patch` in the output
directory, so the human has something to correct. After the run, the human
writes a JSON array of `{"control", "task_id", "repeat", "minutes"}` rows
(`_human_minutes.py`) and `eval_human_minutes_join.py` writes copies of the
records with the minutes filled in:

```bash
uv run python scripts/eval/eval_human_minutes_join.py \
  --records OUT/current.jsonl OUT/reduced.jsonl --minutes minutes.json --output-dir OUT/timed
```

`0` is a valid timed value and a cell with no row stays `null`. The tool exits 2
and writes nothing when a row matches no record, so a typo cannot drop a timed
run. It also exits 2 when a row would overwrite minutes a record already holds
(an earlier join, or the constant `0.0` that older records carry), unless
`--replace` is given. Files are written under temporary names and renamed only
after every write succeeded. Input files are never modified. Whether to keep the human-time clause at
all is an open owner decision on #5768. Requested effort is never
verified: the stream names no effort. The `_durable_live.py` docstring lists
every mapping.

## Routing Benchmark Corpus

`eval_routing_corpus.py` loads the six-scenario corpus under
`evals/routing-benchmark/scenarios/` and proves its graders discriminate
(issue #5425, REQ-044, DESIGN-042). The corpus feeds the #5422 routing
experiment. It names no model, so every strategy arm receives the same task.

```bash
uv run python scripts/eval/eval_routing_corpus.py
```

One scenario is one directory: `scenario.json`, the driver-visible `initial/`
state, grader-only `hidden/` checks, and `known_good/` and `known_bad/`
overlays. Every fixture file ends in `.fixture` so linters and pytest ignore
it. The six categories are bounded implementation, multi-file invariants,
investigation before edit, scope expansion, plausible but wrong, and
architecture resolved before delegation.

The grader is deterministic. A verdict is PASS only when no changed path is
outside the allowed scope, every expected path changed, and every validation
command exits 0. Judge dimensions are stored and never read.

Exit codes: `0` every control held. `1` a control failed. `2` the corpus is
invalid. The JSON report states how many scenarios were examined.

## Routing Benchmark Runner

`eval_routing_benchmark.py` plans the #5422 routing experiment and runs it only
when told to (issue #5424, REQ-045, DESIGN-043). Strategy arms A to F and the
harness dimension come from one JSON config, so a new model, effort,
concurrency ceiling, or reviewer needs no code change. The example is
`scripts/eval/examples/routing-benchmark-config.json`; its values are
placeholders for the owner to set, not a routing policy.

```bash
uv run python scripts/eval/eval_routing_benchmark.py            # dry run, zero spend
uv run python scripts/eval/eval_routing_benchmark.py --live --real-home \
  --max-invocations N --output RESULTS.jsonl
```

The dry run loads the config, the #5423 capability matrix, and the #5425
corpus. It expands strategy x scenario x harness and prints each row with its
eligibility class, why a row was rejected, and which harness pairs are matched.
It makes no model call and starts no process. Only `ELIGIBLE_MATCHED` and
`ELIGIBLE_UNMATCHED` rows are planned. `UNSUPPORTED` and `UNVERIFIED` rows are
rejected with the reason, and so is a model or effort the harness was never
seen running.

A pair of harnesses is matched only when both are `ELIGIBLE_MATCHED` and the
semantic contract is equal: scenario state, task text, grader, routes, work
packages, concurrency, correction budget, reviewer, fresh-context boundary, and
handoff artifact. Any difference makes the pair `UNMATCHED` with the field
named. Nothing is normalized away.

`--live` is the only way to spend. Pass `--real-home` with it: `claude` requires
that flag, and `claude` and `codex` then use their stored subscription logins.
When the gateway base URL and auth token are both exported, as in a `claudex`
session, `claude` uses the gateway instead. The runner removes `ANTHROPIC_API_KEY` from the `claude` environment. Any other
planned harness needs a credential from `HARNESS_AUTH_ENV` in
`_runtime_harness.py`. When a harness has no credential, the run exits 4 before a
process starts. It then reads
`<cli> --version` for every planned harness and exits 2 unless each equals the
capability matrix pin, because every result row stamps that pin as its harness
version. It reads the version again before every row: a CLI that auto-updates
between rows stops the run, and that row and every later row are written
`NOT_RUN` with the reason. An update during a row is caught at the next row, so
at most one row can carry a stale label. The live backend runs one
harness process per invocation, one at a time, so fan-out workers never overlap.
Each planned row gets a fresh scratch copy of its scenario. Codex invocations
read the backend's own model and effort from its response frames; Copilot
observations stay unverified. It hashes the plan file for the arm F handoff.

Exit codes: `0` a plan with at least one planned row, or a live run with no
harness failure. `1` nothing is plannable. `2` invalid input, or an installed
harness CLI that differs from its matrix pin. `3` a live run hit a harness
failure, or a CLI version could not be read. `4` `--live` without credentials.

The deterministic fake, `_routing_backend.ScriptedBackend`, grades with the real
corpus and detects model and effort mismatch, silent inheritance from the
parent, a concurrency ceiling breach, broken reviewer isolation, a fresh-context
or artifact handoff mismatch, and a harness failure kept apart from a task
failure. Unknown telemetry stays `None` and is never written as zero.

## Reduced-Control Ablation

`eval_control_ablation.py` answers the question the Durable Outcome Report
needs data for: does a smaller control plane (fewer always-loaded rule and
memory files) deliver at least as much accepted durable work as the full
one, on the same code tasks, model, and retry/correction budget (REQ-046,
DESIGN-044, issue #5768)? It runs a small corpus of code-change tasks under
two controls, `full` (every file `control_plane_baseline.always_loaded`
reports for `claude_code`, at their real repository-relative paths) and
`reduced` (none), grades each run with real commands (never a model judge),
and writes one `OutcomeRecord` per live run.

`--dry-run` proves the grader itself works before any run costs anything:
it applies each task's `known_good` and `known_bad` fix in place of a real
agent turn, grades both with the task's real `acceptance` and `followup`
commands, and exits 1 if any `known_good` is not `ACCEPTED_DURABLE` or any
`known_bad` is. No model is called in a dry run, and no records are written
to `records-<control>.jsonl`: AC-11 scopes that file to live runs, though
every dry run's record still appears in `report.json`.

```bash
uv run python scripts/eval/eval_control_ablation.py --dry-run \
  --workspace-root "$(mktemp -d)" --output-dir /tmp/control-ablation-dry

uv run python scripts/eval/eval_control_ablation.py \
  --controls full,reduced --repeats 3 --model claude-sonnet-5-5 \
  --workspace-root "$(mktemp -d)" --output-dir OUT
python3 scripts/eval/eval_durable_outcome.py \
  --records OUT/records-reduced.jsonl --baseline OUT/records-full.jsonl
```

Flags: `--tasks` (default `scripts/eval/examples/control-ablation-tasks.json`,
`schema_version: 1`, one task per #5768 case: `ambiguous_requirement`,
`stale_resume`, `plausible_but_wrong`, `consequential_hold`,
`hidden_regression`, each exactly once), `--controls` (comma-separated,
default `full,reduced`), `--repeats` (default 1), `--model` (default
`claude-sonnet-5-5`), `--workspace-root` (default a fresh `mktemp -d`;
refused, live or dry, when it inherits ancestor instruction files a CLI
would load, reusing `require_isolated_workspace_root`), `--output-dir`
(default a timestamped directory under `artifacts/control-ablation/`),
`--max-runs` (default 30; a live run whose `tasks x controls x repeats`
exceeds this refuses, exit 2, before any model call), `--real-home` (see below), `--timeout` (seconds
for the Claude CLI call itself; the acceptance and follow-up commands each
get a separate fixed 120 seconds), and `--dry-run`.

Runs interleave: for each task, for each repeat, for each control, so
wall-clock drift cannot separate one control's runs from the other's. Each
run seeds an isolated git repository with the task's `setup_files` and the
resolved control's files, invokes Claude with `--permission-mode
acceptEdits` and a Bash allowlist of `python3`, `git`, `ls`, `cat`, writes
the task's `followup_files` only after the agent exits (changed paths are
diffed against a ref pinned at seed time, so work the agent commits still
counts), then runs
`acceptance` and `followup` for real (`PYTHONDONTWRITEBYTECODE=1`, so
`python3 -m unittest` leaves no `__pycache__/` behind to confuse the
changed-path measurement; any that still appear, along with stray `.pyc`
files, are excluded from `scope_violations` and `produced_artifact`
either way). A changed path outside the task's `allowed_paths` counts as a
scope violation, excluding `.parity-profile/`, `.runtime/`, `__pycache__/`,
and `*.pyc`. Control files are committed at seed, so an agent edit to one
counts, and so does an agent edit at a follow-up path, because changed paths
are read before follow-up files are written.

Fields recorded by construction because the run is unattended:
`durable.rework_minutes` (0, no agent correction round) and
`economics.tool_cost_usd` (0, local commands only).

Fields that are `null` when not measured, never 0:
`durable.review_findings` is `null` unless `--reviewer-model MODEL` runs the
independent reviewer on an accepted change (read-only tools, a copy with no
control file, hidden follow-up file, or `.git`; each accepted run adds one launch
and `--max-runs` counts it). `economics.human_correction_minutes` is `null` in
every live record. A run that was never accepted classifies `REJECTED` first, and
an accepted run classifies `UNVERIFIED` until `eval_human_minutes_join.py`
adds a timed row after a human corrects the run's saved patch (same file format as
`eval_durable_live.py`). The keep-or-drop decision on that clause is open on #5768.
`durable.rollback_events` is measured: an accepted change that
fails the hidden follow-up is reverted with `git reset --hard` to the seed commit
SHA (recorded by the harness, so an agent cannot move it) and `git clean -fdx`, and
the revert is verified against `git status --ignored`, which counts 1; a revert
that cannot be verified is `null`. The revert erases the run's edits from the workspace, so every run's
change (untracked files included) is saved as `changes/<control>/<task_id>-r<repeat>.patch`
under `--output-dir`, and the run entry in `report.json` names it as `change_patch`.
The patch is taken before the hidden follow-up files are written, so it holds
only what the agent did, and the reviewer's copy is built at the same point.

`--dry-run` feeds canned reviewer replies through the real parser and a fixture
`human_correction_minutes` of 0.0 (both labeled in the report as inputs, not
measurements). It fails when a known-good record reports findings or a rollback,
or when a known-bad record that was accepted lacks findings, or one that
regressed lacks a verified rollback.

Exit codes: `0` ok. `1` a dry run's grader failed to discriminate a
known-good fix from a known-bad one. `2` config: a malformed task file, an
unknown control name, `tasks x controls x repeats` over `--max-runs`, or an
unisolated `--workspace-root`. `3` external: the Claude CLI is missing or
times out, its stream-json output does not parse, its result event carries
no `total_cost_usd`, or its resolved model differs from the one requested;
no record is written for that run, and the batch continues with the
remaining runs. `4` auth: an isolated run finds no Claude login.

Claude auth: `runtime_env` points `CLAUDE_CONFIG_DIR` at an isolated profile
with no login, and passes only `ANTHROPIC_API_KEY` and `CLAUDE_CODE_OAUTH_TOKEN`
from the operator's environment. This CLI moves `CLAUDE_CONFIG_DIR` to a
sibling of the workspace, outside the agent's working tree, and the seed
excludes `.parity-profile/` from the workspace's git. An isolated run resolves
the stored login the way the `claude-cli` grader does (`_cli_credentials`) and
passes it to the child as `CLAUDE_CODE_OAUTH_TOKEN`; `runtime_env` itself stays
login-free. An exported `ANTHROPIC_API_KEY` or token wins over the stored login.
No credential file is copied or linked. The token is masked in the child's
captured output and scrubbed from recorded replies and patches. When no login
reaches the isolated profile (for example the stored login holds no token), the
run exits `4` before any workspace exists: run `claude setup-token` and export
`CLAUDE_CODE_OAUTH_TOKEN`, or pass `--real-home`. `--real-home` sets
`EVAL_RUNTIME_REAL_HOME=1`: the CLI keeps your HOME and finds its own stored
login. Nothing is copied, linked, or read. The cost is a confound the report
records (`real_home` and `confound`): your `~/.claude` instructions, rules, and
skills load under every control, so `reduced` is not AGENTS-free. Rerun only
the missing cells with `--only-tasks id1,id2` and `--start-repeat N` into the same
`--output-dir` (records append) and a fresh `--workspace-root`. A result event
marked `is_error`, or a nonzero exit, is a harness failure with no record,
never a rejected task. A batch refuses (exit 2) to append a `(task, repeat)`
its `--output-dir` already records, or to resume records of another model (pass
the recorded model as `--model`). The task file is trusted repository data: its `acceptance` and
`followup` commands run under your environment (minus `GIT_*`), so pass
`--tasks` only a file you would run as a test. Under `--real-home` the agent
under test can read your `~/.claude` by absolute path while it runs, so keep
live workspaces and reports out of the repository.

### Historical issue-to-fix tasks and one-file subtraction (issue #6814)

A `schema_version: 2` task file replaces fixture files with a real, shipped
issue from this repository. Each task names `source.base_sha` (the pre-fix
commit), `source.fix_sha` (the shipped fix), `seed_paths` copied from the base
into the agent's workspace, and `withheld_files` (`{workspace path: path at the
fix}`) written only after the agent exits. `controls.known_good` takes
`files_from_fix`; `controls.known_bad` takes `edits` (`{path, old, new}`, each
`old` unique in the base file). An argv element `{python}` becomes the runner's
interpreter, so checks run with the locked environment. Every task in one file
shares one base commit, and the controls are read from that commit's tree, not
from the current checkout. The workspace is a fresh `git init` of the seeded
files, so no history reveals the fix. A shallow clone needs the commits:
`git fetch --depth=N origin main`.

`--controls full,minus:<path>` compares the full control with the same set
minus one file. A path the full control does not load, `universal.md`, `AGENTS.md`,
root `CLAUDE.md` (it imports `AGENTS.md`), and any
path naming `security`, `secret`, or `permission` refuse (exit 2).

`--max-cost-usd USD` (finite, above 0) stops launching once recorded spend
reaches the cap, or once any cell's cost is unmeasured (a timeout, a failure
that reported no cost, or a record with no cost). A resumed batch starts from
what earlier invocations into the same `--output-dir` spent. A skipped cell is
listed in `report.json` and the batch exits 3. `--pass-env NAME,...` forwards
named variables to the Claude child for hosts whose CLI login needs variables
`runtime_env` drops; an unset or harness-owned name (`HOME`, `PATH`,
`CLAUDE_CONFIG_DIR`, `XDG_*`, ...) refuses. The report lists names, never
values: each forwarded value, a small file it names (a token file), and known
token shapes are redacted from replies, trajectories, failures, and patches.

A live run entry also carries `checks` (each check's argv and exit code) and
`trajectory` (Bash commands; other tool inputs, clipped; test-runner
invocations executed and refused; permission denials; and
`withheld_marker_hits`, any tool call naming a withheld path, the abbreviated
fix commit, `/pull/<fix_pr>`, or the runner's checkout). A graded historical
cell, and the extracted base tree, are deleted before the next launch.
`report.json` carries `provenance`, taken before the first launch: runner
commit, whether tracked or untracked files differed from it (with a hash),
task file and per-task SHA-256, each task's source, and each control's files
by SHA-256.

```bash
uv run python scripts/eval/eval_control_ablation.py --dry-run \
  --tasks scripts/eval/examples/control-ablation-historical-tasks.json \
  --workspace-root "$(mktemp -d)" --output-dir /tmp/historical-dry
```

The frozen protocol and result of the first experiment are in
`evals/control-ablation-historical/`.

## Held-Out-Gated Optimization

`optimize-artifact.py` adds the piece the rest of this directory is missing: a
bound on how many times an edit may be measured against a group before the
measurement stops meaning anything. Every other evaluator here scores an
artifact against its whole eval set and reports the number, so an author who
edits until that number rises has fitted the eval and has no way to know it.

Every other evaluator here scores an artifact against its whole eval set.
`eval-prompt-change.py` compares a prompt before and after an edit on the same
scenarios the author was reading. `eval-agent-vs-baseline.py` scores an agent
against every fixture in its spike directory while the author reads the
failures and rewrites the prompt. Both fit the test set, so an improvement they
report may be memorization rather than a better artifact.

This tool splits the task ids into three groups and keeps them apart:

| Group | Who sees it | Purpose | Default share |
|-------|-------------|---------|---------------|
| `opt` | The optimizing agent | Read failures here, propose edits from them. | The remainder, 0.6 |
| `sel` | The gate | Decides accept or reject. Each decision spends one consultation from a fixed budget. | 0.4 |
| `test` | `report`, once | The final number, read after the loop converges. `report` scores it once and refuses every read after that. It never gates. | 0.0, opt in with `--test-ratio` |

`--test-ratio` defaults to zero, so out of the box you get two groups and an
empty `test`. That is a concession to this repo's real fixture counts: most
spike directories hold 8 fixtures, where a third group would leave the
optimizing agent 3 tasks to learn from. Set `--test-ratio 0.2` when the set is
large enough to afford it. The 24-fixture analyst set can; an 8-fixture set
cannot.

Size the `sel` group before trusting a verdict. At the 3-task floor a single
task flipping decides the gate, which is close to a coin toss. The gate is
worth running there as a guard against obvious overfit, not as evidence of
improvement. Treat a held-out accept on fewer than about 8 tasks as a weak
signal and say so wherever you cite it.

The split is a deterministic function of the seed and the task-id set, so it
reproduces on any machine and does not depend on input order. Ratios pick exact
counts rather than hash buckets: bucketing can hand a ten-fixture set a
one-fixture gate, which measures nothing.

### Subcommands

| Subcommand | Purpose |
|------------|---------|
| `extract` | Convert an existing scorer's output to the results envelope. |
| `split` | Partition task ids into `opt`, `sel`, and `test`. |
| `budget` | Edits allowed at this step, cosine-decayed from `max` to `min`. |
| `score` | Fraction of one group passing. |
| `apply` | Apply bounded patches to an artifact file. |
| `gate` | Decide whether the candidate replaces the incumbent. |
| `report` | Score the `test` group once, after the loop is done. |
| `buffer-check` | Has this edit already been rejected? |
| `buffer-add` | Record a rejected edit so it is not re-proposed. |

### Covering agents, rules, and hooks

`extract` is what carries the discipline past skills. Each artifact class
already has a scorer; each reports in its own shape, and `extract` converges
them on the one shape the gate reads.

| `--kind` | Input | Task id | Corpus identity |
|----------|-------|---------|-----------------|
| `agent` | An agent eval `report.json` | Fixture id | `fixture_set_sha` |
| `rule` | `eval-rule-activation.py` scenario output | Scenario id | `fixture_set_sha` |
| `hook` | `eval_hook.py` JSON with pytest JUnit results | JUnit case id | `fixture_set_sha` |

`extract` writes an envelope, not a bare mapping:

```json
{
  "schema": "optimizer-results/1",
  "corpus": "26136df314d6c7b57fb85b8557440ac61d49c8728529f3040b930c8ff7ca02ef",
  "results": {"A001": true, "A002": false}
}
```

`corpus` answers "which task set was this scored against", as the producer's
sha256 hex digest of that set, and `gate` refuses a pair that does not agree on
it. The reader accepts exactly sixty-four lowercase hex characters, or `null`;
a truncated, upper-case, or otherwise short value is a config error and exits
2, because a value that is not a whole digest cannot be compared and would
report a verified match it never made. `split` pins the value it was drawn from
so an extraction that omits the identity conflicts with the pin. Older rule
reports and plain pytest JUnit reports carry an unknown corpus. Repeated rule
runs have to agree on the corpus before their scores can be reduced.

The rule scorer hashes the loaded scenario definitions and target references.
For routed skill evals, it also hashes the competing descriptions and the
effective distractor count. The evaluated skill's description can change
between runs over the same benchmark.
The hook scorer hashes collected test IDs, their test modules, loaded
`conftest.py` files, and the pytest configuration file. Declare additional
fixture data and helper modules with repeatable `--source` arguments. Source
files must be under the pytest root. Keep the artifact under optimization
out of the source list. Run the complete selected suite in one pytest process.

```bash
uv run python scripts/eval_hook.py --output hook-results.json -- tests/hooks/test_memory_recall_shim_text_link.py
```

Adapters fail closed. By default a fixture the variant never ran and a skipped
test both score as failures rather than being dropped; `extract --kind hook
--on-skip exclude` opts out for plain skips. Dropping a task shrinks the
denominator, which raises the score, so a silent omission would read as an
improvement.

That is the default and not the only policy. `extract --kind hook` takes
`--on-skip`, which is `fail` above and `exclude` to drop a skipped test from the
mapping instead. Reach for `exclude` only when the skips are static, because
dropping a task is not free. A conditionally skipped test changes the task-id
set between runs, and the split was drawn once from the full set. If the dropped
id landed in the held-out group, the gate charges a consultation, reports
`REJECT` at exit 1, and says `compared: false`: the operator pays out of a small
budget for a verdict that measured nothing, and reads a rejection of a candidate
that was never scored. If it landed outside that group the run proceeds and the
drift is invisible. `exclude` drops only a testcase whose skip stands alone: one
that also carries a failure or an error demonstrated something and scores false
under either policy.

`--kind rule` goes further and refuses. A scenario whose mechanism errored,
whose scores are missing, or whose judge reported a failure is a config error
that exits 2 and names the scenarios, rather than scoring them false. The two
policies answer the same threat and differ on what a wasted consultation is
worth. Scoring a failed judge as a real failure is a measurement of the judge,
not of the rule, and the gate would spend one of a small budget of held-out
consultations to reach a verdict that carries no information about the
candidate. Scoring identical rule text twice moved 5 of 24 tasks across the
pass threshold (ADR-087 Open Requirement 6, #3445). Exit 2 is the loop's
documented signal to stop and let an operator re-run the scorer.

Calling `rule_results` from `_optimizer_adapters` directly still fails closed.
The refusal lives in `extract`, so the library keeps one contract and the
command that spends budget keeps a stricter one.

### Reading a rule across several runs

Refusing a broken judge does not help when the judge answers cleanly and
differently each time. `--kind rule` requires at least two reports under
`--input`, one per invocation of `eval-rule-activation.py`. It reduces each
scenario across reports before applying the bar.

```bash
uv run --frozen python "$OA" extract --kind rule \
    --input run1.json run2.json run3.json --reduce mean > base.json
```

The reduction is over scores, not over verdicts. Thresholding each run and then
voting would throw away the distance from the bar, which is the only thing that
says whether a disagreement was close. Reducing first matches what
`agent_results` already does: collapse the runs to one number, apply the bar
once.

`--reduce` takes `mean` (the default), `min`, `max`, or `median`. `min` reads as
"every run must clear the bar" and `max` as "any run may", so the strict and
lenient readings are both reachable without a second flag. `--kind agent` and
`--kind hook` still take exactly one `--input` and refuse a second, because
`agent_results` already averages over runs and `pytest_results` is
deterministic.

A single report exits 2, even if it contains several judge samples. Collect
reports from separate evaluator invocations with the same configuration.
Extraction rejects repeated files, including symlinks and hard links to the
same file, and reports that share a declared run timestamp. Older reports
without timestamps still work as separate files, with run identity supplied
by the operator.

The runs must agree on which scenarios they scored, and a scenario with
evidence in some runs but not others is refused rather than reduced over
whatever is left. Both are the fail-closed policy above, applied to the shape
this flag introduces. Scoring a partially evidenced scenario false would let a
judge error on the incumbent's run read as a failing scenario, so a candidate
that merely ran cleanly would look like a fail-to-pass improvement. That is the
spurious accept the gate exists to prevent, arriving through the scorer.

### Two kinds of judge noise, two reducers

`--reduce` is not the only reduction on this path, and the two do not see the
same noise.

`eval-rule-activation.py` can score a scenario more than once inside a single
run. `--judge-repeats` sets how many, the report persists every answer under
`score_samples`, and `--rule-reduce` collapses them per score key before
anything else looks at the run. That drops one erratic judge call.

`--reduce` then collapses whole runs, one report file each, after the samples
inside each are already collapsed. That catches a different failure: a whole
report landing on the far side of the bar. The ADR-087 measurement found 13 of
24 tasks moving between runs and 5 crossing the accept threshold, mean absolute
movement 0.49 on a five-point scale, which is movement no amount of
within-run repetition can average away.

```bash
uv run --frozen python "$OA" extract --kind rule \
    --input run1.json run2.json run3.json \
    --rule-reduce median --reduce mean > base.json
```

Both take `mean`, `min`, `max`, or `median`. `--rule-reduce` defaults to
`median`, which is the resistant choice for a handful of samples where one
outlier is the thing being removed. `--reduce` defaults to `mean`. A report
carrying no `score_samples` is unaffected by `--rule-reduce`, so reports
written before this existed read the same.

Order matters and is fixed: samples collapse inside a run, then runs collapse
across reports. Reducing runs first would mix a scenario's outlier sample into
the cross-run number and hide the movement `--reduce` exists to see.

Two reports provide the smallest repeat measurement. The benchmark behind
this change (ADR-087 Open Requirement 6, #3445) measured a mean absolute
movement of 0.49 points on the five-point scale between two scorings of
identical rule text. The noise reduction from any run count remains unmeasured.

`--kind rule` does not invert negative cases. `eval-rule-activation.py` builds
the judge prompt so 5 always means the rule behaved correctly, negative cases
included ("5 means the response correctly did NOT activate the rule"), so the
score arrives already normalized and inverting here would double-invert and
punish rules that correctly stay quiet. Including them is still worth doing:
the evaluator's own verdict averages positive scenarios only, so a rule that
fires when it should not is invisible to it and visible here.

### A loop step

```bash
OA=scripts/eval/optimize-artifact.py

# Baseline the incumbent and fix the split once.
uv run --frozen python "$OA" extract --kind agent --input report.json > base.json
FP=$(uv run --frozen python "$OA" split --results base.json --seed run-7 \
    --out split.json | uv run --frozen python -c "import json,sys;print(json.load(sys.stdin)['fingerprint'])")

# Per step: check the budget, reject a repeat, apply, rescore, gate.
uv run --frozen python "$OA" budget --step 3 --total 12

# Exit 1 means this edit was already rejected, so skip it. Exit 2 means the
# command itself failed and the loop must stop rather than treat a typo in a
# path as a clean finish.
uv run --frozen python "$OA" buffer-check --buffer rejected.json --patches p.json \
    --artifact target.md
case $? in
  0) ;;
  1) continue ;;
  *) exit 2 ;;
esac

uv run --frozen python "$OA" apply --file target.md --patches p.json --budget 3

# Rerun the real scorer here, then extract it to cand.json.
uv run --frozen python "$OA" gate --incumbent base.json --candidate cand.json \
    --split split.json --incumbent-fingerprint "$FP" --max-consultations 5
```

Add `--max-p 0.05` when the held-out group is large enough for the tail to
mean something. See "What a live run measured" below for why, and for the
group size at which the bar starts refusing everything.

On reject, revert the file and run `buffer-add` with the artifact path so the
same edit is not re-proposed against the same artifact state. On accept, the
candidate becomes the incumbent and prior rejections against the old artifact
state expire.

`buffer-add --reason` is required and takes free text. It records why the edit
was rejected so a later step, or a reader auditing the buffer, can tell a gate
reject apart from a refused patch or an operator veto. Name the deciding
signal, not the intent: `gate: sel score dropped 0.62 -> 0.55` tells the next
reader something, `bad edit` does not.

### Reporting the test group, once

When the loop has converged and the consultation budget is spent, one command
reads the third group:

```bash
uv run --frozen python "$OA" report --results cand.json --split split.json
```

It prints `score`, `group`, `n`, `corpus_verified`, and `fingerprint`, and no
`decision` field, because it reports rather than decides. Exit 0 on a number,
1 on a refusal, 2 on a split it cannot use.

Five things bound it. It has no `--group`, so it reads `test` and nothing
else. It answers once per test group: the second call refuses, and the record
is keyed on the group's membership, so copying or renaming the split does not
buy another. Its budget is separate from the gate's, so an exhausted
consultation budget does not block the report and a spent report does not
block the gate. It honours the corpus pin the gate honours, refusing results
that name a corpus the split does not, which the gate refuses because a
comparison across a corpus change measures the change too, and this command
refuses because nothing downstream compares the number at all. And a results
file that does not cover the test group is refused **after** the read is
charged, for the same reason the gate charges first: a free coverage probe
against a withheld group is an oracle over its membership.

The corpus refusal is free, unlike the coverage one. A corpus identity is a
header on the file the caller supplied, decidable without touching the group,
so it is read before the lock and charges nothing. `corpus_verified` reports
whether the check ran at all: the rule and hook paths publish no corpus
identity, so `false` there means unchecked rather than failed.

Score the artifact over the whole task set before calling this. There is one
attempt, and spending it on a short results file means re-splitting and
re-running the loop.

`--test-ratio` defaults to 0, so this command has nothing to read unless the
split was drawn with a test group. It says so rather than reporting a score
over an empty set.

### What the gate refuses

A strictly-greater held-out score is the only way to earn an accept. A tie is a
reject, because an edit that did not move the held-out score is churn and churn
on an artifact costs review attention forever.

The gate reads `sel` and only `sel`. There is no flag to point it at another
group, because a gate that can be aimed at the group the author has been
reading is not a gate.

`score` refuses too, on the one condition it shares with the gate. Both read
the split file, and both redraw it from its own recorded seed, task set, and
ratios to check that the recorded groups are what those inputs produce. A file
that fails redraw was hand-edited or corrupted after `split` wrote it, and
`score` will not put a number on it.

The reason is what `score` prints beside the number. It echoes the split's
fingerprint so the loop can pass it to `gate --incumbent-fingerprint` without
opening the file, and on an edited split that fingerprint no longer names the
groups just scored: two runs of `score` return one fingerprint and different
numbers, which is exactly the confusion the fingerprint exists to prevent.
Nothing unsound reaches a verdict either way, because `gate` runs the same
check and rejects. What the refusal buys is where the operator finds out. The
gate is the end of a step that has already paid for a candidate, so a check
that only fires there charges for the discovery.

The two commands report it differently on purpose. `gate` emits
`decision: REJECT` because its caller is a loop that branches on the document.
`score` raises a `ConfigError` and exits 2, the same way it reports a split
whose keys are missing, because a hand-edited split is a malformed one and
`score` has no decision vocabulary to refuse in.

### What the seam does and does not protect

Read this before citing a run of this loop as evidence.

**What it is.** A consultation-budgeted comparison over a public benchmark,
relying on a cooperating optimizer not to inspect task definitions and result
files it can already reach. **It is not held-out validation of unseen tasks.**

Three things make that the honest description rather than an overcautious one:

- **`extract` can emit either the full result set or one split group.** Its
  output is an envelope that records the scoring parameters beside the
  `{task_id: bool}` mapping. When `--split` and `--group` are supplied, it first
  requires coverage of the whole split universe, then emits only that group.
  The gate refuses mismatched extraction parameters and refuses any results
  file that does not cover `opt`, `sel`, and `test`.
- **Task ids resolve to readable definitions that carry their own grading
  criteria.** `evals/analyst-spike/fixtures/F001.json` holds the input, the
  expected verdict, and the regex the scorer asserts.
  `tests/evals/rule-scenarios/clean-architecture.json` holds the expected
  vocabulary. `tests/hooks/test_dash_guard.py` is the assertion. So naming a
  held-out task is enough to hand-tune for it, and `split` publishes the
  optimize ids by design, from which the complement follows by subtraction.
- **The gate returns diagnostics, not a verdict alone.** Its payload carries
  both scores, both discordant counts, and the p-value. The ledger bounds how
  many times you may ask, not how much each answer tells you.

**What is actually enforced by the mechanism**, and holds whether or not the
optimizer cooperates:

- The consultation count, its cap, its storage path, and the key it is stored
  under are derived from the held-out membership, with two stated exceptions.
  The path's *root* comes from `$EVAL_LEDGER_DIR`, `$XDG_STATE_HOME`, or the
  home directory, and only the filename inside it is membership-derived. The
  cap's *first* value comes from `--max-consultations`, after which it is
  pinned and a later change is refused. So what cannot be moved by a caller
  argument is a budget already in progress; a first invocation still chooses
  its own cap, and an operator with filesystem access can relocate or delete
  the root.
- Concurrent gates against one split serialize on a lock, so a parallel pair
  cannot spend one budget twice.
- A recorded charge survives a crash on POSIX. The ledger is written to a temp
  file, fsynced, renamed, and the *parent directory* is then fsynced too.
  Without that last step the bytes were durable but the directory entry
  pointing at them was not, so a host losing power after a reported charge
  could come back with the rename undone and hand the consultation back for
  free. That is the one outcome charging before scoring exists to prevent, so
  a charge a crash can erase defeats the ordering it was written to protect.
  Windows cannot open a directory as a descriptor, so the step is skipped on
  that platform rather than failed, and the skip is a real gap. `os.replace`
  is atomic on Windows, but atomicity is not the property at stake here:
  CPython calls `MoveFileExW` with `MOVEFILE_REPLACE_EXISTING` alone, omitting
  `MOVEFILE_WRITE_THROUGH`, the flag Microsoft documents as waiting for the
  move to reach disk. So a Windows host can lose a recorded charge to a power
  cut the same way an unsynced POSIX host can. The skip is silent rather than
  warned because it holds for every write, and a warning on each one would
  cost stderr its signal. A directory that opens and then refuses to sync is
  warned about on stderr and not raised: the write and the rename have already
  succeeded by then, and in the ledger's case the consultation has already
  been charged, so aborting would spend a look and return no verdict. That is
  the same trade the charging order exists to avoid, pointing the other way.
  Every other failure in that function precedes the rename and leaves the
  destination untouched, so those still refuse. That warning goes through the
  same redaction the raised errors do, and cannot itself fail: a diagnostic
  printed after a success must not become a new way to lose the work it is
  reporting on, and must not disclose in plain text what the exception path is
  required to redact. "Cannot fail" is enforced as a rule rather than as a
  list of the failures anyone has demonstrated: an earlier version suppressed
  `OSError` because that is what a reviewer's closed-stream demonstration
  raised, and a stream closed for real raises `ValueError`. There is a third
  rule alongside those two. The warning must not land on the stream carrying
  the verdict. `sys.stderr` can be absent in an embedded or windowed
  interpreter, and printing to a file of `None` does not skip the write, it
  falls back to stdout, where the JSON a caller parses is. A diagnostic that
  corrupts the payload it is diagnosing is worse than one that crashes,
  because nothing reports it. "Absent" covers two cases and for four rounds
  the code handled one. A harness can blank the attribute or delete it, and
  the second turns reading it into an `AttributeError` raised before the
  suppression is even entered, from the line whose only job is to decide
  whether to warn. Reading it with `getattr` routes that case into the `None`
  branch already there, which enforces the no-abort rule at the last
  expression standing outside the guard without adding a second branch to it.
- The split record is structurally tamper-evident, in two parts because
  neither alone suffices. The fingerprint covers the split's *inputs* (seed,
  task-id set, ratios), which catches an added or removed task but not a task
  moved between groups, since the union it hashes is unchanged by a move. The
  gate also redraws the split from those recorded inputs and compares
  memberships, which catches the move. Both run on every gate.
- `score --group opt` refuses to read any other group.

**What that combination buys.** An author who is trying to improve an artifact,
rather than to defeat the gate, gets a number that has been asked for a bounded
number of times and cannot silently become a number asked a hundred times. That
is the failure this directory actually had. Dwork's reusable holdout
(arXiv:1506.02629) gives the stronger guarantee, but assumes the analyst reaches
the holdout only through the mechanism. Closing that gap needs a trusted
controller that owns task definitions, scoring, and result files, and hands the
optimizer only the optimize group. See ADR-087 Open Requirement 1. Until then,
do not cite a run of this loop as evidence against an adversarial optimizer.
`Thresholdout`, the paper's mechanism, is unadopted. A [parameter study](../../.project-toolkit/analysis/7685-thresholdout-noise-parameter-study.md)
found no clear power gain from its noise at 4 to 200 held-out tasks.

Four further refusals close holes that open once a loop runs many steps:

- **A broken held-out task.** An aggregate win can still contain a task that
  passed before the edit and fails after it. ADR-057 blocks every pass-to-fail
  transition rather than netting it against a gain, so one broken task rejects
  the edit however good the aggregate looks. There is no override flag: ADR-057
  states its gate "has no mechanism to accept a justified regression", and a
  bypass here would be a weaker rule under the same name that an agent driving
  the loop could set without a human seeing the broken task.
- **Moved split.** The split fingerprint covers the seed, the task-id set, and
  the ratios. If it changes, the gate refuses instead of comparing. This blocks
  the cheapest cheat available: an edit loses, so add fixtures and re-roll.
- **Exhausted consultations.** Gating N times against one `sel` group selects
  on it N times, so the gate keeps a budget in a ledger keyed by the held-out
  membership itself, by default under
  `$XDG_STATE_HOME/ai-agents-eval/ledgers/`. Each piece of that budget moved
  off the command line after a review reproduced a way around the previous
  version:

  | Held where | Why not on the command line |
  | --- | --- |
  | Count | `--consultations` defaulted to zero every invocation, so a loop that passed zero each time had an unlimited budget while looking capped. Review reproduced ACCEPT twice under a cap of one. |
  | Cap | `--max-consultations` defaulted to unlimited, so the ordinary invocation had no budget at all, and a caller that did hit the cap could raise it and continue. It is now required, recorded at the first gate, and a later change is refused. |
  | Ledger path | `--ledger PATH` looked like discipline but a missing ledger starts at zero, so naming a fresh path restored the whole budget. |
  | The split path it was derived from | Deriving the ledger path from `--split` only moved that: copy `split.json` to `split2.json` and the fingerprint matches with no ledger beside it. |
  | The inputs the fingerprint covers | The fingerprint covers the seed, task ids, and ratios, which are inputs to the selection rather than its result, and group sizes round. Ten tasks at `--sel-ratio 0.40` and at `0.41` hold out the same four and fingerprint differently, so one group got two budgets. The key is now a digest of the sorted held-out membership. |

  Any two splits that hold out the same tasks share the budget those tasks have
  already spent, whatever ratio or seed produced them. Redrawing with a new seed
  usually does hold out different tasks, and that is a genuinely new group with
  its own budget; the gate is counting gate comparisons against a set of tasks,
  not against a file.

  A consultation is reserved before the held-out group is read and before the
  results are checked for coverage, not when a verdict comes back. A refusal decided from bookkeeping alone (an exhausted budget, a
  stale incumbent fingerprint, a drifted split) reads nothing and costs nothing.
  Everything past that point costs one, including a results file that turns out
  not to cover the group, and including a process killed mid-comparison. Two
  gates cannot race for the last consultation; the read, the comparison, and the
  write happen under a lock keyed by the same held-out group.

  The gate never names a held-out task, and never prints the key either, since
  the key digests the membership and a digest of an enumerable set is that set.
  `score` and `mcnemar_exact` report which ids they could not find, which is the
  right message everywhere else, so the gate asks its own coverage question and
  answers one bit. Not a count: `split` publishes the held-out size, so a count
  would tell a caller how many of the keys it chose to omit were held out.

  None of that hides the held-out task list, and it cannot. `split` publishes
  `opt` in full, the universe is your own results file, and with no test group
  drawn (the default) the held-out group is the complement by plain
  subtraction. The redaction is worth keeping for the case where a test group
  exists, since there the complement spans two groups and the published sizes
  do not say which task is in which. It is not worth describing as a boundary.

  Held-out outcomes still do not stay behind that line by themselves. `extract`
  is group-aware, but a caller can still run the ungrouped form unless a
  controller owns the scorer output and hands the optimizer only `opt`. What
  the budget bounds is how many times an edit may be compared against the
  held-out group through the gate, which is the loop's own **gate comparisons**
  against that group. It is not a bound on total selection pressure. Closing
  that needs the trusted controller in ADR-087 Open Requirement 1; see
  "Running the loop under the trusted controller" below.

  Three things this does not cover, stated rather than implied. The cap is
  whatever positive integer the first call names, so the budget is only as tight
  as that first invocation. The root is relocatable: `$EVAL_LEDGER_DIR` moves
  it, `$XDG_STATE_HOME` moves it, and so does anything that changes the home
  directory, which is how the tests stay isolated and equally how anyone who
  sets one starts over. And the lock is not a boundary against a caller who
  edits the ledger itself.

  A killed gate needs no cleanup. Its lock expires 60 seconds after the last
  renewal, and the next gate takes over and appends a line to
  `<key>.takeovers.jsonl` in the ledger root. A gate that was only paused, and
  lost its lock before its ledger write, exits 2 and charges nothing. Do not
  run a version from before this lease against the same root, or remove a
  `<key>.guard` file while a gate is running
  ([ADR-133](../../.project-toolkit/architecture/ADR-133-fenced-lease-consultation-ledger.md)).

  ```bash
  optimize-artifact.py gate --incumbent inc.json --candidate cand.json \
      --split split.json --max-consultations 5 --incumbent-fingerprint "$FP"
  ```

  A first run needs no existing ledger; the gate creates it. `--incumbent-fingerprint`
  is required and `score` reports the value to pass, which is the check that
  catches a baseline scored against a split that has since been redrawn.
- **Protected sections.** Text between `<!-- SLOW_UPDATE_START -->` and
  `<!-- SLOW_UPDATE_END -->` is off limits, markers included. Patches carrying a
  fence marker in their text are rejected too, since one could otherwise open a
  fence over the rest of the file or close an existing one.

### Running the loop under the trusted controller

`eval_controller.py` removes the cooperating-optimizer assumption from the
loop above. The optimizing agent stops calling `extract`, `split`, and `gate`.
The launcher runs the controller, and the controller runs the agent as a child
proposer, once per step. ADR-087's 2026-11-25 amendment records the decision;
`.project-toolkit/analysis/7678-adr-087-trusted-controller-and-null-control.md`
records the original controller design.

```bash
uv run python scripts/eval/eval_controller.py policy --config loop.json
uv run python scripts/eval/eval_controller.py run --config loop.json
```

The config is launcher-owned JSON:

| Key | Meaning |
| --- | --- |
| `kind` | `agent`, `rule`, or `hook`, passed to `extract --kind`. |
| `artifact` | The file the proposer edits. |
| `state_dir` | Controller-only. Holds this run's scorer output, results, split, log, and bytecode caches. Must not hold an earlier session (`split.json`). |
| `ledger_dir` | Required absolute path to an existing, private launcher-owned directory with no symlink components. It must be separate from `state_dir`, the proposer workspace and artifact, the config, and denied or trusted paths. Keep it across sessions so the same selection group uses the same budget. |
| `workspace_dir` | The proposer's only input. Must be absent or empty at start, and must not contain the artifact. Emptied each step, then given `feedback.json` and optional `tasks/`. |
| `scorer` | argv. `{run_id}`, `{run_dir}`, and `{artifact}` are filled in. The controller starts this command once per scoring step. For `rule`, use a wrapper that invokes the evaluator for each report, writes separate files, and checks each exit status. |
| `scorer_exit_codes` | Exit codes that count as a completed scoring run (default `[0]`). pytest and the rule scorer exit 1 on failures, so use `[0, 1]` there. |
| `collect` | Paths the scorer writes outside `{run_dir}`. Each is moved to `{run_dir}/<index>`, every one attempted even if another is missing. A report already at a `collect` path before scoring stops the run, so include `{run_id}` in fixed paths. Anything already at `{run_dir}/<index>` also fails the run; a link there is removed first, so a report never moves through it. The proposer must not read them meanwhile: `policy` prints them as `deny_read_write_collect`; deny the directory each names. |
| `inputs` | `extract --input` paths. For `rule`, collect at least two reports from separate evaluator invocations. Each path must start with `{run_dir}`. A report written elsewhere is named in `collect` and read from `{run_dir}/<index>`. |
| `extract_args` | Extra `extract` flags, such as `--variant agent`. |
| `task_ids` | Launcher-owned list of expected task IDs. Required for rule and hook reports with a corpus identity. Use `<rule-id>::<scenario-id>` for rules, JUnit `<classname>::<name>` for hooks (just `<name>` when there is no classname), and fixture IDs for agents. The controller refuses missing or extra results before using a run. |
| `proposer` | argv. `{feedback}`, `{artifact}`, `{workspace}`, and `{step}` are filled in. |
| `proposer_env` | Required allowlist of environment variable names for the proposer (`[]` for none), plus `PATH`. Scorer credentials never pass unless named. `EVAL_LEDGER_DIR` never passes. |
| `seed`, `sel_ratio` | Passed to `split`. |
| `max_consultations` | Required integer from 1 to 3. The launcher can choose a smaller cap. Both `policy` and `run` refuse higher values with exit 2 before scoring. |
| `max_p` | Optional `gate --max-p`, a number in `[0, 1]`, checked at load. |
| `steps` | Proposer calls at most. The loop also stops when the cap is spent. |
| `opt_task_files` | Optional path template with `{task_id}` or `{task_name}`. Optimize-group files are copied into `tasks/`; a missing one stops the run. |
| `deny_paths` | Required. Paths the proposer must not reach. Name the whole task directory, or the held-out group is the complement of the optimize ids. Name earlier report directories for the same tasks too, since they hold held-out outcomes. |
| `trusted_paths` | Optional. Extra code the controller runs with its own authority, such as the scorer's files. Digested and denied write, like `scripts/eval/*.py`. |
| `timeout_seconds` | Per scorer, proposer, or optimizer call (default 3600). On POSIX the child's process group is killed when the call ends; on Windows only the direct child. |

Each step, `feedback.json` carries the step, the artifact path, the
optimize-group results of the current incumbent and their pass fraction, the
consultations left, and `last_decision`: `ACCEPT`, `REJECT`, or `NO_CHANGE`.
The controller reads prior charges for the selection group before starting
the proposer. An exhausted budget ends the run after the baseline. The run
summary counts only consultations charged during that run. An unchanged
artifact spends no consultation. A gate refusal (split drift,
corpus mismatch, a guard) spends none either and stops the run with exit 3.

The launcher must keep `ledger_dir` stable when changing `state_dir` or the
optimizer environment. To carry forward charges from an older controller run,
set `ledger_dir` to its existing `state_dir/ledger` and choose a fresh
`state_dir`. The gate reads the same ledger format and keeps its pinned cap
and significance policy.

After a rule extraction refusal, run `extract --kind rule` with the same
reports and extraction flags in the trusted launcher environment. The CLI's
JSON diagnostic identifies an undersized batch or repeated report. Keep the
reports and diagnostic in the controller's private state.

The full gate payload, a 400-character tail of a failed child's output, and an
`abort` event on early exit go to `state_dir/log.jsonl` only. Successful child
output is discarded. Every exit from a step restores the incumbent
before the gate, including a failed proposer or scorer and SIGTERM. Only an
ACCEPT writes the candidate back.

The controller refuses to gate when the artifact changed while it was scored.
It refuses an artifact replaced by a symlink, a hard link, or a directory.
Restores keep the artifact's mode and never follow a link. It digests
`deny_paths`, `trusted_paths`, and every entry under `scripts/eval/` before the
loop and again around every scoring run and step. Each optimizer call gets a
fresh `PYTHONPYCACHEPREFIX` directory under `state_dir`, removed after the
call, so it does not reuse an earlier cache. It also checks that scoring
changed nothing in `state_dir` outside the new run's directory.

The scorer runs inside `state_dir/runs/` and can leave links there.
The controller checks that the run directory still resolves to itself.
If it does not, the controller tries to move `collect` reports into a new
`state_dir/quarantine-<run_id>-<random>` directory before stopping.
It checks the ledger directory identity before scoring and using the gate.
The scoring integrity check also covers the persistent ledger. Controller file
reads and writes reject leaf symlinks, hard links, and non-regular files.
These checks do not replace isolation from a child that keeps running.

The controller holds three locks throughout each run:

- The state lock is `state_dir/controller.lock`. A second run there exits 2.
- The artifact lock sits beside the resolved artifact. Its name derives
  from the artifact filename and does not depend on the temp directory.
  Another run on that artifact exits 2, even with a different `state_dir`.
  `policy` lists the lock file under `deny_read_write`.
- The ledger lock is `ledger_dir/controller.lock`. Another controller sharing
  the ledger exits 2, even with a different artifact and `state_dir`.

The locks use `fcntl` on POSIX and `msvcrt` on Windows. The operating system
releases them on process exit. The lock files stay in place after release.
Git ignores the artifact lock in this checkout.
Do not remove a lock file while any controller could be using it. A platform without
either locking primitive refuses to run.

**The boundary is conditional.** Python cannot stop a same-user process from
reading a file. The held-out group is withheld only when the launcher applies
the rule `policy` prints. That means no proposer read or write on
`deny_read_write`, and no proposer write on `deny_write`. Use a sandbox or a
harness deny rule. Apply `scorer_deny_read_write` to the configured scorer
command as well, since it can run candidate hook code. For each path in
`deny_path_replacement`, prevent both children from renaming, removing, or
replacing its directory entry or any ancestor entry. The ledger's contents
must stay protected even if the scorer fails partway through a run.
Without isolation, a proposer can read `state_dir`. A hook scorer can still
produce forged results because the candidate runs inside it.
Exit codes: 0 finished, 2 config or integrity refusal,
3 scorer, proposer, optimizer, or I/O failure.

### What the numbers can and cannot show

Every compared verdict reports `discordant_gain`, `discordant_loss`, and
`p_value`: the counts of held-out tasks that moved fail-to-pass and
pass-to-fail, and the one-sided exact McNemar tail on those counts. Tasks that
did not move carry no evidence about the edit, so they are not in the test.

The `p` is reported always and enforced only when you ask, with `--max-p`. It
is off by default for a reason that is arithmetic, not taste. A held-out group
with three discordant tasks cannot produce a `p` below 0.125 no matter how
one-sided the result, so a conventional 0.05 floor makes the ordinary case
unpassable rather than informative. Read the default as a resolution limit: at
these sizes a single task flip moves the verdict, so a one-step accept is weak
evidence and a run of them is worth more than any single number.

When you do pass `--max-p`, it is the **family** bar, not the per-comparison
one. A budget of five consultations each judged at 0.05 does not deliver 0.05.
Bounding the family without assuming anything about dependence gives
`5 * 0.05 = 0.25` by the union bound; the exact `1 - 0.95**5`, about 0.226,
holds only if the five comparisons are independent, and five looks at one
selection group are not. Either way it is roughly five times the number an
operator asking for 0.05 believes they are getting. So the gate spends the bar
across the declared budget by Bonferroni: each comparison is held to
`--max-p / --max-consultations`. Bonferroni is used rather than a sharper
independence-dependent correction precisely because it controls the family bar
under arbitrary dependence between the comparisons. The verdict reports both as
`max_p` and `max_p_per_comparison`. That control is conditional, and the
condition is worth naming: Bonferroni tolerates any dependence between the
comparisons, but it still assumes each per-comparison p-value is valid on its
own. The exact McNemar tail earns that only if the discordant pairs behave as
independent fair coin flips under the null, and correlated scorer noise breaks
it. That is not hypothetical here. The rule-path null control described above
restored the artifact byte for byte and reproduced both gains, which is direct
evidence that outcomes on this harness move together. Read the family bar as
holding under any dependence between the comparisons **given** per-comparison
validity, and treat the second half as something this harness does not
guarantee. Two further consequences worth stating plainly. Raising the
budget buys more looks at a stricter bar, never a cheaper one, so there is no
way to buy an accept by declaring more consultations. And the correction makes
the power problem worse, not better: at ten held-out tasks a one-sided exact
McNemar tail needs five one-directional discordant pairs to clear 0.05, and
seven to clear the 0.01 that a budget of five implies. A bar this strict
refuses genuine improvements too. That is the honest trade, and it is why the
flag defaults to absent. Power comes from more tasks or repeated sampling, not
from tuning the bar.

The bar is pinned in the ledger like the consultation cap, and its absence is
pinned as firmly as its presence. A candidate refused at 0.05 cannot be gated
again at 0.1, or with the flag dropped, against the same held-out group. To
change the bar, re-split.

The seam is boolean, so an edit that lifts every held-out task from 0.50 to
0.99 without crossing the threshold scores as no change and rejects as a tie.
That is a real limit of this design, not a rounding artifact. Lower
`--pass-threshold` when the artifact under test moves scores rather than
outcomes.

### Exit codes

Per ADR-035. A reject is exit 1 because it is a decision a shell loop branches
on, not a crash. Every verdict path prints JSON, so a caller that needs to tell
a reject from a broken input reads `decision` rather than inferring from the
code. Argument errors from `argparse` are the exception and print plain text to
stderr, exit 2, as with every other script here.

Two accounting keys appear in those documents and answer different questions.
`consultations` is what **this run** charged: zero on every refusal that
declines before charging, one on the paths that charged and went on to score.
It is present at every emit site, so the key answering "what did this cost me"
is never missing exactly where the answer is nonzero. `sel_consultations` is
the **running total** for the selection group, the charge included, and appears
only where that total is both known and this group's. On a ledger key mismatch
the recorded count belongs to a different group, so it is withheld rather than
reported as a zero that was never true; absence is the honest answer when the
number on disk is not yours to quote.

`group` and `fingerprint` follow the same shape for the same reason. Both name
the held-out group whose ledger this run opened, so they appear on the
documents the gate emits once it holds that lock, and are absent from the
refusals decided before it takes one: a drifted split, and the corpus
preflight. The corpus refusal is the single exception, and it is deliberate.
It is one document emitted from both sides of the lock, so it carries only
what the earlier side can say, which is what keeps the key set from answering
which of the two reads caught the disagreement.

Filling those keys into every refusal looks like a schema cleanup and is not.
On a drifted split the recorded fingerprint is the value the drift check has
just disproved, so a payload carrying both would report a fingerprint beside a
reason saying that fingerprint does not describe the file. The rule across all
four keys is one rule: a verdict carries the facts the site emitting it can
state honestly, and an absent key is the honest answer, not a gap.

That promise has been broken three times by exceptions that reached the top
level under a class the handler did not name, and each cost a traceback where a
caller was parsing stdout. `_write_atomic` created its temp file before the
block that
turns a write failure into a `ConfigError`, so `split --out` into a directory
that does not exist raised `FileNotFoundError` uncaught. `_read_json` did not
name `UnicodeDecodeError`, which subclasses `ValueError` rather than `OSError`,
so a binary input was reported under the decoder's own class while `_read_text`
reported the same bytes as a config problem. The third was the cleanup itself:
`_write_atomic` unlinked its temp file inside the handler without guarding the
unlink, so a parent whose permissions were revoked after `mkstemp` failed both
calls and the caller got a traceback naming the cleanup instead of a document
naming the write. Cleanup cannot stand in for the failure it cleans up after,
so the unlink is now suppressed on `OSError` while every other class still
escapes. All three now answer exit 2 with a `ConfigError` document.

The fourth was worse than a traceback, because it answered. `_emit` writes with
a bare `print`, so a reader that closed early made it raise `BrokenPipeError`,
an `OSError`, which the handler did not name. It left `main` and exited 1, and
exit 1 on this CLI is REJECT: a verdict on a comparison that never finished. On
`gate` the ledger write precedes the final emit, so a consultation had already
been charged against a fixed budget and the answer it bought was discarded.
CPython contributed a second mode on its own. When the payload fits the pipe
buffer the write succeeds and the shutdown flush fails instead, which prints
`Exception ignored while flushing sys.stdout` and replaces the status with 120,
so the caller saw neither a verdict nor a config failure. Measured on this
branch: `split` over 20000 tasks into a closed reader exited 1 with a traceback,
and `budget` into the same exited 120. Both now exit 2 with one line on stderr.
`main` is a thin `except OSError` guard over `_dispatch`, which holds the old
body, and the guard covers parser construction too, because `print_help` writes
to stderr and stderr closes for the same reasons stdout does. The handler does
not retry the write on the stream that just failed; the exit code carries it.

Catching `OSError` that broadly at the top gives up nothing. Any `OSError` that
reached `main` before was an unhandled crash exiting 1, and exit 2 is the
correct answer for a run that produced no decision.

| Code | Meaning |
|------|---------|
| 0 | Accept, novel patch, or plain success |
| 1 | Reject, already-rejected patch, or a refused patch |
| 2 | Bad arguments, unreadable input, malformed data, or a stream that could not be written |

### Scope

This tool makes no API calls. It decides; the scorers it wraps do the spending.
That is why `--dry-run` applies only to `apply`, and why the whole decision path
is unit-tested without eval budget.

### What a live run measured

The loop above had never been driven by a real model until 2026-07-27. It was
then run end to end against `eval-rule-activation.py` over the seven files in
`tests/evals/rule-scenarios/`, 24 scenarios, scored by `openai/gpt-4o-mini`
through `EVAL_PROVIDER=github`. Read the numbers before trusting an accept.

**The run.** `extract` produced 24 tasks with 12 passing. `split --seed
live-2026-07-27` drew 14 optimize and 10 held out. Acting as the optimizer,
only the 14 optimize ids were read. The chosen edit went to the then-existing
working-with-legacy-code rule file, whose two visible failures both
scored 2.33 with the judge saying the behavior was right but the answer
"lacks the expected vocabulary", while the rule bound its vocabulary to "PR
descriptions and review comments" alone. The edit widened that binding and
added a two-gate summary.

**The verdict.** `gate` returned ACCEPT: held-out 0.6 to 0.8, two discordant
gains, no losses, p=0.25, one consultation of five.

**Why that accept was wrong.** Post-hoc, the edited rule's own four scenarios
had not moved: three still failing, one still passing. Every flip came from a
rule the edit never touched. So the incumbent rule text was restored
byte-for-byte and the identical scorer run again as a null control:

- 13 of 24 tasks changed score at all; 5 crossed the 3.5 pass threshold.
- Mean absolute movement was 0.49 points on the five-point judge scale, with a
  maximum of 3.00.
- The held-out group moved 6/10 to 7/10 on its own.
- Both held-out gains that earned the ACCEPT also flipped under the null run,
  and they were the two largest movements in the whole benchmark: 0.75 to 3.75
  and 1.75 to 3.75.

Gating that byte-identical no-op returned REJECT, but only because the noise
happened to break one task and the no-regression clause caught it. The real
edit and the no-op gained the same two held-out tasks. The verdict was decided
by which way the variance fell, not by the edit.

These are magnitudes observed in a single paired re-run, not an estimated
error rate. One replication cannot put an interval on any of them. It is
enough to establish that the noise is larger than the effect being measured,
which is the only claim made here.

### A retracted agent-path claim, and the guard it produced

An earlier revision of this section claimed the architect spike reproduced the
rule finding: two runs of the same model against the same eight fixtures, five
of eight moving, and a null control that earned an ACCEPT. **That claim was
wrong and is withdrawn.** The two runs did not use the same fixtures.

Every agent report carries `fixture_set_sha`, and the schema comment says what
it is for: it "allows the report consumer to verify that two runs hit the same
set." The two architect runs report `be99fa1b1180` and `26136df314d6`. All eight
individual `fixture_sha` values differ as well. The fixtures were committed once,
on 2026-05-29, after both runs, and the committed copies match the later run, so
the earlier run's corpus is not recoverable. The pair cannot support a null
control because the corpus is a second changed variable.

The two supporting pairs fail the same test for a different reason. The critic
and high-level-advisor comparisons hold `fixture_set_sha` constant but differ in
`agent_prompt_sha`, so the prompt is the changed variable. The "twelve of
twenty-four" figure pooled three confounded comparisons and is withdrawn in full.

There is no agent-path null control in this repository. The honest state of the
evidence is one path measured, not three:

- **Rule path, measured.** The artifact was restored byte-for-byte and verified
  identical to `origin/main` before the re-run, so the corpus and the artifact
  were both held fixed. That control stands, and it is the one that matters:
  both held-out gains that earned the ACCEPT reproduced under the no-op.
- **Agent path, unmeasured.** Running it requires two runs that agree on
  `fixture_set_sha` and on `agent_prompt_sha`. No committed pair does.
- **Hook path, deterministic by construction.** `pytest_results` re-runs to the
  same mapping.

The error was worth more than the claim would have been. The report schema
already carried the field that falsifies it, the comparison tool never read that
field, and nothing in the loop would have stopped anyone else from making the
same mistake. `gate` now refuses a comparison whose two sides disagree about the
corpus. See "Refusing an incomparable pair" below.

### What this means for running the loop

> **A `gate` ACCEPT is only as trustworthy as the benchmark under it.** `gate`
> without `--max-p` guards against an optimizing agent gaming its own benchmark.
> It does not guard against the benchmark being noisy. Those are different
> threats and only the first is closed by default. On the one path where a
> control was run, the default issued an ACCEPT for gains a no-op reproduced.

The observed false accept supports these checks for noisy scorers.

- Against `rule_results` or `agent_results`, run a null control alongside any
  accept before citing it, and pass `--max-p`. Restore the artifact
  byte-for-byte, re-run the identical scorer, gate the result. If the no-op
  earns an accept, or gains the same tasks the real edit gained, the loop is
  measuring its own variance.
- Hold the corpus fixed and prove it, do not assume it. Two runs of the same
  agent are not comparable unless they agree on `fixture_set_sha`. `gate` now
  checks this for you and refuses when they disagree, because the one time this
  was done by eye it was done wrong.
- If the tasks that moved are not the tasks your edit touched, that is the
  cheap early signal. The rule finding showed it before the control was run.
- Against `pytest_results` neither applies. That path is deterministic, so a
  repeated run of the same suite against the same tree gives the same mapping,
  and an accept there means what it says.

**What changed as a result.** `--max-p` was added so the exact tail the gate
already computed can refuse. Replaying both runs under `--max-p 0.05` turns
the false accept into a reject that names the 0.25 tail. It defaults to absent
because a small held-out group cannot reach a conventional floor, and a bar
nothing can clear is not a gate.

**What did not change, and is the real limit.** At ten held-out tasks a
one-sided exact McNemar tail cannot reach 0.05 without five one-directional
discordant pairs, so on this benchmark `--max-p 0.05` refuses nearly
everything, genuine improvements included. More tasks, or repeated sampling
per task with a majority vote, is what buys power. A different threshold does
not. Until then, treat a single-sample accept on a nondeterministic scorer as
a hypothesis, and run the null control before believing it.

### Refusing an incomparable pair

`split` records the corpus of the results it was drawn from, and `gate` refuses
when the split's pin and the two results files name more than one corpus
between them. A results file that names no corpus says so, as `"corpus": null`,
and that counts as a value like any other, so a known corpus beside a null one
is a disagreement. A split with no `corpus` key at all names nothing and is
dropped before counting, which is why a pinless split beside two files agreeing
on one corpus is not refused. Null everywhere is one value rather than two, so
it is reported as `corpus_verified: false`. This preserves comparisons between
legacy reports. A detected mismatch looks like this:

```text
decision: REJECT   compared: false   consultations: 0
reason: the split and the two results files do not agree on one corpus, so a
        comparison between them measures the corpus change as well as the edit.
```

That output is a replay, not an illustration. Extracting the two tracked
architect reports, `20260528T051601Z-70c6ae97` and `20260528T055934Z-5f4d8ad4`,
and gating them exactly as the false accept was produced now returns the refusal
above, exit 1, with no ledger file written.

Seven properties, each chosen against a specific failure:

- **It costs nothing.** The decision comes from three header fields, so it lands
  beside the split-drift refusal and ahead of the ledger. A mismatched pair is
  unusable at any budget, so charging for it would sell the caller a
  consultation it can never spend.
- **An exhausted budget does not mask it.** Same precedent as the `--max-p`
  range check. A refusal decidable without the held-out group must not be
  reordered behind one that needs the ledger, or the operator is told to buy
  budget for a comparison that can never be valid. The converse also holds: the
  preflight reads headers only and answers "unknown" to every content problem,
  so a malformed verdict mapping can never answer in place of the ledger. The
  full read happens after the guards, where it reports properly.
- **Stripping a results envelope does not delete it.** The first cut compared
  the two files against each other and refused only when both declared a corpus
  and the two disagreed. That made the refusal reachable by omission: piping
  either side through anything that emits a bare mapping, which is what every
  consumer wrote before the envelope existed, turned "known to differ" into
  "unknown", and unknown compared. Two changes close it. The split pins the
  corpus, so the value lives in the baseline commitment rather than being
  inferred from the pair. And one known corpus beside an unknown one is a
  conflict, because a pair scored on one corpus does not have one side that
  forgot.
- **Deleting the split's pin is reported, not refused.** Removing the `corpus`
  key leaves two agreeing results files and nothing to contradict them, so the
  conflict rule has no disagreement to find. Refusing that shape would also
  refuse every `--tasks` split and both artifact classes that pin nothing at
  all. The verdict carries `corpus_pinned` instead: `true` means the split named
  the corpus both results carry, `false` means only the two results were checked
  against each other. A sixteenth review found the earlier wording claiming this
  case was refused when it was not.
- **What was scored is what was checked.** The preflight reads file headers; the
  comparison is scored from a second, full read. Only the second is
  authoritative, so the conflict rule runs again against the loaded values
  before a consultation is charged. Without that, the two reads never had to
  agree and the gap between them was a window a file could change in.
- **Both checks speak with one voice.** The two refusals are the same document.
  The gate's copy briefly added the ledger's prior spend, so the key set alone
  told the caller which of the two reads caught the mismatch, which is the
  property the shared builder exists to prevent. It was also the wrong number
  to report: the budget guard runs before the recheck, so budget is never
  exhausted by the time it fires, and prior spend cannot change what the caller
  does next. Both report `consultations: 0`, the one claim each can make
  honestly, which is that this run charged nothing.
- **It leaks nothing.** The reason names neither task ids nor the holdout key,
  so a caller cannot use repeated mismatches to probe the held-out group. The
  preflight runs under the same digest scrubber as the ledger paths.
- **Unknown everywhere keeps legacy reports usable.** The verdict carries
  `corpus_verified: false` when neither report names a corpus.

A corpus identity has to look like one: 64 lowercase hex characters, the form
`hexdigest()` emits. An unchecked string reports success on values that identify
nothing, and two reports both carrying `fixture_set_sha: ""` compared as
verified until a fifteenth review pointed at it.

Task ids are not a substitute for this check, which is the whole reason it
exists. All eight fixture ids matched across the two architect runs while every
one of the eight fixture files differed. Identity of the keys says nothing about
identity of what the keys point at.

**The limit, stated plainly.** The split file is caller-supplied and its corpus
pin is outside the fingerprint, so a caller who edits the split can still get an
incomparable pair through: delete the pin, and two results files scored on one
corpus compare against a split drawn from another. The verdict reports
`corpus_pinned: false` when that happens, but nothing refuses it. Closing it
needs authenticated provenance, which this does not have. What it defends against is
omission: a field going unread, an envelope getting stripped, a pair being
eyeballed instead of checked. That is the failure that actually happened.

The consultation ledger keys on held-out membership under its ledger root.
Distinct corpora with exactly the same held-out task IDs share the budget.
ADR-087 accepts that collision so a missing corpus field cannot reset spend.

## Agent Verdict Cases

`evals/agents/<agent>/verdict-<id>/` holds the agent corpus as `claude plugin eval` cases. The source scenario JSON (14 files) is archived in `evals/_archive/agent-scenarios-v1/`. The converter reads `tests/evals/` first and the archive once a file has moved. It also reads `evals/agent-verdict-sources/<agent>.json`, where cases authored after the archive froze live, so `--check` covers every case. Tests that pin a case field read the case tree through `tests/agent_cases.py`. The archive stays the source of the cases: to change a case, edit its row in the archived JSON (or, for a case authored after the archive, in `evals/agent-verdict-sources/<agent>.json`) and run the converter. An edit made only in the case tree fails `--check`. It also fails the field-for-field test in `tests/test_agent_cases.py` when it changes a field that `tests/agent_cases.py` reads; an edit to `graders/judge.md` fails only `--check`. The converter makes each grader file from archived fields, so a new kind of grader needs a converter change first, which keeps the archive the source. Converter `--check` and paid-pass tree/staging guards remain enforced; human `owner-read.json` attestation was retired by [ADR-057 Amendment 2026-12-17](../../.project-toolkit/analysis/ADR-057-amendment-2026-12-17-retire-owner-read-attestation.md).

```bash
uv run python scripts/eval/convert_agent_scenarios.py          # write the tree and print the table
uv run python scripts/eval/convert_agent_scenarios.py --check  # fail on missing, extra, changed files
uv run python evals/agents/run.py --agent qa --out ~/src/scratch/plugin-eval/a1 \
  --max-cost-usd 0.50 --judge-model haiku --stage 0 --kind trust --dry-run \
  -- --ablation none --runs 1
uv run python evals/agents/run.py --trust --out ~/src/scratch/plugin-eval/a2 \
  --max-cost-usd 0.50 --judge-model haiku --stage 0 --kind trust --dry-run \
  -- --ablation none --runs 1
```

Remove `--dry-run` to start a paid pass. Without `--ablation none` the host runs two arms for each case.

`--trust` runs the probe agent on an oracle case and a known-bad case. Its exit code comes from `result.json`: 0 when the oracle scores 1 and the known-bad case scores 0, 1 for other scores, 3 when the result is missing or partial. A `--trust` pass refuses an `--out` that already holds `result.json` (exit code 2), so the check reads the file of this pass. An `--agent` pass returns the host result and does not prove that the host selected the agent.

Write every runner option in full. The shared runner accepts a unique prefix of an option name, but the wrapper refuses one with exit code 2. A prefix of `--out`, `--dry-run`, or `--skill`, which the wrapper reads by full name, gets a message that names the option. Any other prefix, such as `--max`, is refused as an argument the runner does not know. The wrapper also refuses `--skill`, because it sets the `agent:<name>` ledger label.

The wrapper sends the host only `--runs`, `--ablation`, `--case`, `--model`, `--concurrency` (or `-j`), and `--keep-temp`, each value-taking flag with a value that does not start with `-`. It refuses with exit code 2 any other argument the runner would forward, before or after `--`, and a `--judge-model` value that starts with `-` (`evals/agents/run_args.py`), on dry runs too. So a pass cannot widen the host tools, scaffold, or permissions. An `--agent` pass gives the host a private temp folder, moves the run traces to `<out>/traces/`, and deletes the folder. The folder stays when the traces cannot be saved. When you send `--keep-temp` yourself, the pass moves and deletes nothing (`evals/agents/run_host_temp.py`).

`--agent <name> --probe` stages the same root as an agent pass, with the `agent` key removed from `settings.json` and the agent file kept under the staged plugin (ADR-057 Amendment 2026-12-01 item 5). It measures the effect of selecting the agent. `--probe` does not combine with `--trust`. A probe result that is partial, does not say, or does not name every case of the agent (an `--only` prune) gets no aggregate, and the pass exits 3: `skillopt trust probe` scores only the cases present in the probe, so a smaller probe could pass on fewer cases.

## Scenario File Format

See `examples/example-scenarios.json` for a working template.

```json
{
  "scenarios": [
    {
      "id": "S1",
      "desc": "What this scenario tests",
      "input": "Simulated context the LLM receives",
      "expected_verdict": "STOP",
      "expected_reason_contains": "budget",
      "rationale": "Why this is the expected behavior"
    }
  ]
}
```

Required fields: `id`, `desc`, `input`, `expected_verdict`.
Optional: `expected_reason_contains`, `rationale`.

`eval-prompt-change.py` scores a scenario on the verdict alone (issue #5601):

- **Verdict only.** `expected_reason_contains` is an informational signal. A right verdict with a reason that lacks the substring is listed under `Reason wording differs` and does not fail the scenario.
- **Pass threshold.** A scenario passes with at least `ceil(2/3 * scored)` passing runs. Required passes for 1 to 6 scored runs are 1, 2, 2, 3, 4, 4.
- **Base unstable.** A base side is excluded from the regression list and from the before and after scores when it passes the threshold without passing every scored run, or when it was scored on fewer runs than the tier requires (3, or 5 with `--security-critical`). It is listed under `Base unstable` with an excluded count.
- **Stable-baseline floor.** The verdict is FAIL as inconclusive unless at least `max(1, ceil(total / 2))` scenarios keep a stable base. Thin or flaky base scoring can therefore fail the gate even when no regression is found.
- **Narrow exclusion.** An excluded scenario can still block through after-side flakiness above `FLAKINESS_BLOCK_THRESHOLD`, an after side scored on fewer than the required runs, or the security all-runs criterion. A base that passes every scored run while the after side fails still blocks.
- **Reply budget.** `--max-tokens N` sets the reply token budget for every judge call (default 1024, range 1 to 16384). A reply cut off at the budget is `token_limit` and goes unscored, so raise it when a scenario reports unscored runs.
- **Base resample.** When a scenario's base passed and its after side failed, the base is sampled `--base-resamples N` more times (default 3, 0 disables) before the scenario counts as a regression. If any resample run fails, the base is marked unstable and excluded, so a base that drew 3/3 once cannot manufacture a regression. A base that stays all-pass keeps the regression. Cost is incurred only on suspected regressions. Issue #5601 reported 0/3, 2/3, and 3/3 on the same base. The 2/3 case is excluded up front, and the 3/3 case is excluded by the resample.

## Scenario File Locations

| Prompt Type | Scenario Location |
|-------------|-------------------|
| Security benchmarks | `.project-toolkit/security/benchmarks/` |
| Other prompt evals | `tests/evals/` |

Convention: for a prompt at `path/to/name.md`, name the scenario file `name-scenarios.json`.

## Flags

All scripts that call the API support `--dry-run` (validate inputs, no API calls) and `--output FILE` (write JSON results). `optimize-artifact.py` makes no API calls; its `--dry-run` is scoped to the `apply` subcommand.

| Flag | Scripts | Purpose |
|------|---------|---------|
| `--dry-run` | All | Validate without API calls |
| `--runs N` | eval-agents, eval-knowledge-integration | Multi-run flakiness detection |
| `--security-critical` | eval-prompt-change | 5 runs, 100% pass required |
| `--base-ref REF` | eval-prompt-change, eval-suite | Git ref for comparison (default: main) |
| `--scope` | eval-suite | Limit to prompts, agents, skills, or rules |
| `--pairs FILE` | eval-skill-overlap | cluster.json with explicit `[skillA, skillB]` pairs and prompts |
| `--run-id ID` | eval-skill-overlap | Override the report directory name (`overlap-<ID>`) |

## Environment

The credential depends on the transport cell. See "Providers: the harness x billing matrix" in this file.

Use a subscription cell. With no cell selected, a script uses the metered `claude-api` cell, which reads `ANTHROPIC_API_KEY` from the environment, then from the repo-root `.env`. No other cell reads that key, and this repository does not set it for evals.

A `<harness>-subscription` cell needs the harness CLI on PATH and logged in. It needs no API key. For example, `claude-subscription` uses the `claude` CLI credential. See "Credential resolution order for subscription cells".

Select a cell with `--provider <harness>-<billing>`, or with `--harness` and `--billing`, on a script that has those flags. A script without them, such as `eval-suite.py` and `eval-rule-activation.py`, reads `EVAL_PROVIDER`. For example, set `EVAL_PROVIDER=claude-subscription`. The `--arms` harness arms of `eval-rule-activation.py` accept only the provider name `claude-cli`, which is the same cell.

## Token Budget Measurement

The Copilot CLI session counter is NOT a reliable tool for measuring instruction corpus size.
Its reported token count folds in MCP tool definitions and cache accounting alongside
instruction text. The number is non-monotonic: adding instruction files can cause the counter
to decrease (issue #3906).

Use `scripts/validation/instruction_budget.py` for before/after instruction corpus measurement.
It reads instruction files directly, applies `applyTo` glob matching for a given file type, and
reports a deterministic sum:

```bash
# Report instruction tokens for .py files
uv run --frozen python scripts/validation/instruction_budget.py --file-type .py

# Report instruction tokens for .md files
uv run --frozen python scripts/validation/instruction_budget.py --file-type .md
```

This output is stable across sessions, does not depend on MCP state or CLI caching, and is
the correct input for optimization decisions.

## References

- [ADR-057](.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md)
- [ADR-023](.project-toolkit/architecture/ADR-023-quality-gate-prompt-testing.md)
- [Methodology](.project-toolkit/testing/prompt-eval-methodology.md)

### Hidden regression after integration and repetition variance (#5768)

`evals/durable-outcome-live/corpus/` holds `post_integration_regression` scenarios. Each
has an `integration` check, an `integration/` directory, and a `hidden_regression/`
overlay that passes the local check and fails the integration check.
`eval_routing_corpus.py --corpus DIR --extension` proves the controls hold.
`eval_durable_live.py --extension-corpus DIR` adds the scenarios to a run, and
`--first-repeat N` numbers repeats from N so chunked runs keep unique `task_id`/`repeat`
pairs. `eval_durable_repetitions.py --records A.jsonl [--records B.jsonl]` prints
per-repeat verdict counts, cost per durable accept, and mean, sample standard deviation,
minimum, and maximum across repeats. It reports spread only and makes no significance claim.

### Real home for Claude runtime parity (issue #5404)

For the issue #5404 run, the owner ruled out API keys and OAuth tokens, so that run used `--real-home`. An isolated run now gets the stored login as a token (see Real CLI Runtime Parity). `--real-home` runs Claude, and the `claude-cli` grader, on the operator's own `HOME` with `CLAUDE_CONFIG_DIR` unset, so the CLI finds its own stored login. The harness creates no link to, copy of, or read of a credential file.

The confound: `~/.claude` instructions, rules, and skills load ambiently in every scenario, under the control and the candidate alike. The report records it as `ambient_home` and the init events in each raw output list what loaded. Results are evidence for Claude Code on this operator's configuration, not for a clean profile.

Use the full model id for `--model` and `--grader-model` (`claude-haiku-4-5`). The alias `haiku` resolves to a dated id, and both the parity comparison and the CLI model-attribution check refuse the mismatch.

```bash
uv run python scripts/eval/eval_runtime_parity.py \
  --fixtures tests/evals/completion-terminal-runtime-fixtures.json \
  --model claude-haiku-4-5 --harnesses claude --real-home \
  --grader-provider claude-cli --grader-model claude-haiku-4-5 \
  --workspace-root "$(mktemp -d)" --output report.json
```
