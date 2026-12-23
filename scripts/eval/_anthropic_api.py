"""Shared Anthropic API utilities for evaluation scripts.

This module provides common functions for loading API keys, calling the
Anthropic Messages API, and loading custom prompt JSON files. Used by
eval-agents.py and eval-knowledge-integration.py.

`call_api_response` keeps stop metadata (REQ-037); `call_api` is its text view.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import urllib.error
import urllib.request
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import _eval_common as eval_common

# Sibling imports; loaded under the same EVAL_DIR sys.path entry every
# caller of this module already uses to reach them by bare name.
from _anthropic_response import MessageResponse, parse_message_response, record_provider_metadata
from _billing_matrix import is_default_anthropic
from _cli_credentials import parse_dotenv
from _eval_errors import TemperatureDeprecatedError

if TYPE_CHECKING:
    from _plan_runner import SpendCeiling

ACTIVE_SPEND_CEILING: ContextVar[SpendCeiling | None] = ContextVar("spend_ceiling", default=None)

# Single source of truth for the default eval model (issue #2858): a model
# bump is a one-line change here. `claude-sonnet-5-5` is priced in
# `_eval_common.py`. It replaced `claude-sonnet-5`, which the local CLIProxy
# hub rejects with HTTP 400 "unknown provider for model" (2026-11-25).
# `call_api` retries once without `temperature` when the API rejects it.
DEFAULT_MODEL = "claude-sonnet-5-5"

_MODELS_ENDPOINT = "https://api.anthropic.com/v1/models"
_MAX_ERROR_BODY_BYTES = 65536


def load_api_key() -> str:
    """Load ANTHROPIC_API_KEY from environment or .env file.

    Searches for the key in:
    1. ANTHROPIC_API_KEY environment variable
    2. .env file in the script's directory or parent directories (up to 10 levels)

    Returns:
        The API key string.

    Raises:
        RuntimeError: If the key is not found in the environment or any .env file.
            Callers at the CLI boundary should catch this and sys.exit(1) if
            process termination is appropriate.
    """
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key.strip()

    # CWE-22 mitigation: only consult `.env` files inside the repository
    # root, never walk up arbitrary parent directories. An attacker that
    # plants a `.env` higher in the filesystem MUST NOT be able to feed
    # the runner credentials. `parents[2]` is the repo root for this
    # script's canonical layout (`scripts/eval/_anthropic_api.py`); a
    # symlink to `__file__` would relocate `parents[2]`, so reject those
    # too. The check MUST run before `resolve()` because `resolve()`
    # dereferences the symlink and would mask the attacker-controlled path.
    raw = Path(__file__)
    if raw.is_symlink():
        raise RuntimeError(
            "ANTHROPIC_API_KEY load aborted: refusing to resolve symlinked "
            "module path (CWE-22 defense)."
        )
    here = raw.resolve(strict=True)
    repo_root = here.parents[2]
    candidates = [repo_root / ".env"]
    for env_path in candidates:
        if env_path.is_symlink() or not env_path.exists():
            continue
        found: dict[str, str] = parse_dotenv(
            env_path.read_text(encoding="utf-8"), ("ANTHROPIC_API_KEY",)
        )
        if "ANTHROPIC_API_KEY" in found:
            return found["ANTHROPIC_API_KEY"]

    raise RuntimeError(
        "ANTHROPIC_API_KEY not found in environment or repo-root .env file. "
        "The default claude-api cell needs it: set the variable or add it to .env at the repo "
        "root. To run with no API key, set EVAL_PROVIDER=claude-subscription, or pass "
        "--provider claude-subscription (--grader-provider for eval_runtime_parity.py)."
    )


def load_api_key_for_selected_provider(provider: str | None = None) -> str:
    """Load the Anthropic key, or return "" when another transport is selected.

    Every eval entry point wants a credential precondition so a long run does
    not die on call one. Only the default urllib path needs *this* credential
    though: a non-default provider loads its own inside its provider object,
    and `copilot-cli` has none at all. Entry points that call `load_api_key()`
    unconditionally make `EVAL_PROVIDER` unreachable from the command line even
    though `call_api` honors it, which is how the harness ended up unable to
    run against the models this repository is actually operated in.

    Mirrors the no-op condition `verify_model_available` already applies, so
    the preflight pair agrees on which transport is in play.
    """
    selected = provider if provider is not None else os.environ.get("EVAL_PROVIDER")
    if not is_default_anthropic(selected):
        return ""
    return load_api_key()


def _call_selected_provider(
    selected: str | None,
    messages: list[dict[str, str]],
    system: str,
    model: str,
    max_tokens: int,
    temperature: float | None,
    seed: int | None,
    metadata: dict[str, object] | None,
) -> str | None:
    if selected is None:
        return None
    from _providers import resolve_provider

    if is_default_anthropic(selected):
        return None
    selected_provider = resolve_provider(selected)
    kwargs: dict[str, object] = {
        "messages": messages,
        "system": system,
        "model": model,
        "max_tokens": max_tokens,
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    if seed is not None:
        kwargs["seed"] = seed
    text = cast(str, selected_provider.complete(**kwargs))
    fingerprint = eval_common.require_str_or_none(
        getattr(selected_provider, "system_fingerprint", None),
        "system_fingerprint",
    )
    if metadata is not None and fingerprint is not None:
        metadata["system_fingerprint"] = fingerprint
    record_provider_metadata(selected_provider, metadata)
    return text


def _build_messages_request(
    api_key: str,
    messages: list[dict[str, str]],
    system: str,
    model: str,
    max_tokens: int,
    temperature: float | None,
) -> urllib.request.Request:
    """Build the `POST /v1/messages` request. `temperature=None` omits the
    field entirely, for the retry after the model rejects it as deprecated.
    """
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    if temperature is not None:
        body["temperature"] = temperature
    if system:
        body["system"] = system
    return urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )


def _reachable_model_hint(api_key: str) -> str:
    try:
        list_available_models(api_key)
    except Exception:
        print(
            "warning: reachable-model lookup failed: provider details redacted",
            file=sys.stderr,
        )
        return ""
    return ". Requested model is unavailable; query the models endpoint for reachable model IDs"


def _read_error_body(error: urllib.error.HTTPError) -> str:
    """Return the HTTP error body as text, or "" when it cannot be read."""
    try:
        return error.read(_MAX_ERROR_BODY_BYTES).decode(errors="replace")
    except (OSError, ValueError, AttributeError):
        return ""


def _read_messages_response(
    request: urllib.request.Request,
    api_key: str,
) -> object:
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode(errors="replace"))
    except urllib.error.HTTPError as error:
        # Inspect the raw body before it is redacted below. Only the error
        # type and the billing verdict survive into the message; the text is
        # discarded immediately and never logged or re-raised.
        detail = _read_error_body(error)
        if error.code == 400 and eval_common.is_temperature_deprecated_message(detail):
            raise TemperatureDeprecatedError from None
        message = eval_common.safe_http_error_message("Anthropic API", error.code, detail)
        if error.code == 404:
            message += _reachable_model_hint(api_key)
        raise RuntimeError(message) from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise RuntimeError(
                "Anthropic API request timed out after 120s. "
                "The service may be slow or unreachable."
            ) from None
        raise RuntimeError(
            "Anthropic API network error: error=network_failure; provider details redacted"
        ) from None
    except TimeoutError:
        raise RuntimeError(
            "Anthropic API request timed out after 120s. The service may be slow or unreachable."
        ) from None
    except json.JSONDecodeError:
        raise RuntimeError(
            "Anthropic API returned invalid JSON: error=invalid_json; provider response redacted"
        ) from None


def call_api_response(
    api_key: str,
    messages: list[dict[str, str]],
    system: str = "",
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1024,
    temperature: float | None = 0.0,
    provider: str | None = None,
    seed: int | None = None,
    metadata: dict[str, object] | None = None,
) -> MessageResponse:
    """Call the selected provider and return the structured response.

    ``provider`` overrides ``EVAL_PROVIDER``. The default uses Anthropic
    urllib; other values route through ``_providers``. Provider-controlled
    failure details and exception causes are not serialized.

    A non-default provider carries no stop metadata: termination ``"unknown"``.
    While ``ACTIVE_SPEND_CEILING`` holds a ceiling, every urllib attempt
    reserves its maximum cost first and settles it against reported usage.
    """
    selected = provider if provider is not None else os.environ.get("EVAL_PROVIDER")
    record_provider_metadata(None, metadata)  # a reused dict keeps no stale provider keys
    alternate = _call_selected_provider(
        selected,
        messages,
        system,
        model,
        max_tokens,
        temperature,
        seed,
        metadata,
    )
    if alternate is not None:
        return MessageResponse(alternate, None, "unknown", ())

    def _send(include_temperature: bool) -> object:
        request = _build_messages_request(
            api_key,
            messages,
            system,
            model,
            max_tokens,
            temperature if include_temperature else None,
        )
        spend_ceiling = ACTIVE_SPEND_CEILING.get()
        if spend_ceiling is not None:
            spend_ceiling.reserve()
        result = _read_messages_response(request, api_key)
        if spend_ceiling is not None and isinstance(result, dict):
            spend_ceiling.settle(result.get("usage"))
        return result

    result = eval_common.call_with_temperature_fallback(
        _send, lambda exc: isinstance(exc, TemperatureDeprecatedError)
    )
    if not isinstance(result, dict):
        raise RuntimeError(
            "Anthropic API returned an unexpected payload shape: "
            "error=invalid_response; provider response redacted"
        )
    return parse_message_response(result)


def call_api(
    api_key: str,
    messages: list[dict[str, str]],
    system: str = "",
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1024,
    temperature: float | None = 0.0,
    provider: str | None = None,
    seed: int | None = None,
    metadata: dict[str, object] | None = None,
) -> str:
    """Call the selected provider and return assistant text.

    Text view over `call_api_response`. A passed `metadata` dict also gets `termination`,
    `stop_reason`, `output_tokens` when reported, and `refusal_category` on a refusal.
    """
    response = call_api_response(
        api_key, messages, system, model, max_tokens, temperature, provider, seed, metadata
    )
    if metadata is not None:
        metadata.update(termination=response.termination, stop_reason=response.stop_reason)
        if response.refusal_category is not None:
            metadata["refusal_category"] = response.refusal_category
        if response.output_tokens is not None:  # never clobber a provider's own count
            metadata["output_tokens"] = response.output_tokens
    # Per-file mypy resolves the sibling import as Any; the field is str.
    return cast(str, response.text)


def _parse_model_ids(result: object) -> list[str]:
    if not isinstance(result, dict):
        raise RuntimeError(
            "Anthropic models endpoint returned an unexpected payload shape: "
            "error=invalid_response; provider response redacted"
        )
    data = result.get("data", [])
    if not isinstance(data, list):
        raise RuntimeError(
            "Anthropic models endpoint returned an unexpected 'data' shape: "
            "error=invalid_response; provider response redacted"
        )
    ids: list[str] = []
    for entry in data:
        model_id = entry.get("id") if isinstance(entry, dict) else None
        if not isinstance(model_id, str) or not model_id:
            raise RuntimeError(
                "Anthropic models endpoint returned a malformed model entry: "
                "error=invalid_response; provider response redacted"
            )
        ids.append(model_id)
    return ids


def list_available_models(api_key: str, *, timeout: int = 30) -> list[str]:
    """Return the model ids reachable with ``api_key`` via ``GET /v1/models``.

    Args:
        api_key: The Anthropic API key.
        timeout: Socket timeout in seconds.

    Returns:
        A list of model id strings (``data[].id``). May be empty if the
        account exposes no models.

    Raises:
        RuntimeError: On HTTP error, network failure, timeout, or invalid
            JSON. Provider-controlled details and exception causes are not
            serialized. Callers that want fail-open behavior on infrastructure
            errors should catch this.
    """
    req = urllib.request.Request(
        f"{_MODELS_ENDPOINT}?limit=1000",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode(errors="replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            eval_common.safe_http_error_message(
                "Anthropic models endpoint", e.code, _read_error_body(e)
            )
        ) from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise RuntimeError(f"Anthropic models endpoint timed out after {timeout}s.") from None
        raise RuntimeError(
            "Anthropic models endpoint network error: error=network_failure; "
            "provider details redacted"
        ) from None
    except TimeoutError:
        raise RuntimeError(f"Anthropic models endpoint timed out after {timeout}s.") from None
    except json.JSONDecodeError:
        raise RuntimeError(
            "Anthropic models endpoint returned invalid JSON: "
            "error=invalid_json; provider response redacted"
        ) from None

    return _parse_model_ids(result)


def verify_model_available(
    api_key: str,
    model: str,
    *,
    provider: str | None = None,
    timeout: int = 30,
) -> None:
    """Fail fast before the first scored call if ``model`` is unreachable.

    Preflight for the eval harness (issue #2857). Semantics follow the repo
    fail-open/fail-closed doctrine:

    - **Protocol violation (fail-closed):** the key reaches ``/v1/models`` and
      ``model`` is not in the returned list -> raise ``RuntimeError`` without
      persisting provider-controlled model ids, so a live run never spends on
      a dead model id.
    - **Infrastructure error (fail-open):** the ``/v1/models`` lookup itself
      fails (network down, auth error, malformed body) -> print a warning to
      stderr and return, letting the run proceed and surface the real error
      (now 404-enriched) at first call rather than blocking on a flaky probe.

    No-ops when ``EVAL_SKIP_MODEL_PREFLIGHT`` is set (truthy) or when a
    non-default provider is selected (those adapters self-manage credentials
    and model routing).

    Args:
        api_key: The Anthropic API key. Ignored for non-anthropic providers.
        model: The model id the run intends to use.
        provider: Optional transport selector. ``None`` falls back to the
            ``EVAL_PROVIDER`` env var.
        timeout: Socket timeout in seconds for the probe.

    Raises:
        RuntimeError: If the model is provably unreachable (fail-closed).
    """
    if os.environ.get("EVAL_SKIP_MODEL_PREFLIGHT"):
        return

    selected = provider if provider is not None else os.environ.get("EVAL_PROVIDER")
    if selected and not is_default_anthropic(selected):
        return

    try:
        reachable = list_available_models(api_key, timeout=timeout)
    except RuntimeError as e:
        # Infrastructure error: fail open so a flaky probe cannot block a run.
        print(
            f"WARNING: model preflight skipped ({e}). "
            "Proceeding; a bad model id will surface at first API call.",
            file=sys.stderr,
        )
        return

    # A successful probe that does not list `model` means it is provably
    # unreachable with this key -> fail closed. An empty list is the same
    # signal (the probe worked and returned zero models), so it also fails
    # closed rather than silently proceeding to a guaranteed 404.
    if model not in reachable:
        raise RuntimeError(
            "Requested model is not reachable with this API key. "
            "Query the models endpoint and pass a reachable model ID."
        )


def load_custom_prompts(path: str) -> dict[str, list[dict[str, Any]]]:
    """Load prompts from a JSON file.

    The file may either contain a top-level mapping of ``{name: [prompts]}``
    or wrap it under a ``prompts`` key. Validates structural shape at the
    CLI boundary and raises ``RuntimeError`` with an actionable message on
    invalid input. Per-item content is trusted downstream.
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("prompts"), dict):
        prompts = data["prompts"]
    else:
        prompts = data
    if not isinstance(prompts, dict):
        raise RuntimeError(
            f"Invalid prompts file {path}: expected top-level object mapping names to lists."
        )
    for name, items in prompts.items():
        if not isinstance(items, list):
            raise RuntimeError(
                f"Invalid prompts file {path}: entry '{name}' must map to a list of prompt objects."
            )
        for index, entry in enumerate(items):
            if not isinstance(entry, dict):
                raise RuntimeError(
                    f"Invalid prompts file {path}: entry '{name}' item {index} must be an object."
                )
    return prompts
