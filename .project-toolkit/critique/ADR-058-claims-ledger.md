# ADR-058 claims ledger (amendment 2026-12-28)

Checked 2026-12-28 on branch `fix/7652-eval-model-defaults`. The rows cover the claims that the amendment adds.

| Claim | Kind | Check | Result |
|---|---|---|---|
| The hub answers `claude-sonnet-4-6` with HTTP 400. | Behavior | One `POST /v1/messages` to the local hub, 2026-12-28T17:37:18Z | 400, "credit balance is too low". VERIFIED |
| The hub answers `claude-sonnet-5-5` with HTTP 200, with and without `temperature=0`. | Behavior | Two `POST /v1/messages` calls, 2026-12-28T18:11Z | 200 and 200, served model `claude-sonnet-5-5`. VERIFIED |
| The served model applies `temperature=0`. | Behavior | The response does not say | NOT CLAIMED. The amendment says "requests" |
| `eval-agent-vs-baseline.py` imports the shared `DEFAULT_MODEL`. | Path | `grep -n DEFAULT_MODEL scripts/eval/eval-agent-vs-baseline.py` at `151ae8300` (2026-12-28) | One import from `_anthropic_api`, no local constant. VERIFIED |
| The shared default is `claude-sonnet-5-5`. | Path | `DEFAULT_MODEL` in `scripts/eval/_anthropic_api.py` | VERIFIED |
| A model that reports `temperature` as deprecated gets the call again without it. | Behavior | Read `call_with_temperature_fallback` in `scripts/eval/_eval_common.py` | `send(True)`, then `send(False)` on that error only. VERIFIED |
| The `claude-cli` transport drops `temperature`. | Behavior | Read `complete` in `scripts/eval/_claude_cli.py` | `del max_tokens, temperature, seed`. VERIFIED |
| Re-Baseline Cadence trigger 1 is a model version bump. | Quote | Read the ADR section | VERIFIED |
| No check compares the table with the constant. | Absence | `git grep -nE "ADR-058-agent-eval-discipline" -- '*.py' '*.yml'` over the repository at `151ae8300` (2026-12-28) | No hit reads the symmetry table. VERIFIED |
| The runner passes `--model` on each adapter call. | Behavior | Read `_AnthropicTransport.__call__` in `scripts/eval/_eval_api_adapter.py` | `model_id` is a call argument, not a constructor field. VERIFIED after a correction |
| The transports request `temperature=0`. | Path | Read `scripts/eval/_eval_api_adapter.py` | `temperature=0.0` in the transport call, not in `AnthropicAPIAdapter`. VERIFIED after a correction |
| The security agent keeps its variance gate before trigger 1. | Quote | Read "Cadence Trigger After This Spike" in the ADR | "do NOT supersede the variance-investigation gate". VERIFIED after a correction |
| The review action pins its own model. | Path | Read `.github/actions/ai-review/action.yml` | A separate `claude-sonnet-5-5` default. VERIFIED after a correction |
| With no provider set, `eval-agent-vs-baseline.py` posts to `https://api.anthropic.com`, not to the hub. | Behavior | Read `_default_transport_factory` in `scripts/eval/_eval_api_adapter.py` and the URL in `scripts/eval/_anthropic_api.py` | VERIFIED. Added after review finding K1 |
| OpenAI reasoning models and Copilot CLI do not apply `temperature=0`. | Behavior | Read the module docstring of `scripts/eval/_eval_api_adapter.py` | VERIFIED. Added after review finding A4 |
| The hub answers `claude-opus-5-5` with HTTP 200 (the default panel's reference tier). | Behavior | One `POST /v1/messages` to the local hub, 2026-12-28T17:37:18Z | 200. VERIFIED |

## Refuting seat

One `analyst` seat on Haiku, 2026-12-28. It found 4 factual errors in the first draft: the last 4 rows. The amendment now carries the corrected text.
