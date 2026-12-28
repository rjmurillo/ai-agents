"""Anthropic API adapter for eval-agent-vs-baseline.

DESIGN-004 §5.4 (AnthropicAPIAdapter). Thin wrapper over `_anthropic_api`
that adds retry policy, error categorization, and structured stderr logs.

Retry policy (REQ-004 AC-3, DESIGN-004 §Failure Modes):
- Transient (408, 429, 5xx, timeout) is retried only while the wall budget
  allows. When the next attempt plus its backoff would reach
  `total_timeout_seconds`, the call records `error_category=timeout_total`
  instead. Transient describes the error, not a promise of a second call.
- Non-transient 4xx (any other 4xx): record `outcome=error` immediately, no retry
- Max 3 attempts, exponential backoff with jitter (base=1s, max=30s). The wall
  budget can end a sequence after one attempt, so 3 is a ceiling, not a count.
- A status outranks a text hint when both are present, so a 4xx whose response
  body mentions a timeout stays non-transient.
- `temperature=0` is sent on every call, but not every transport honors it.
  Anthropic paths and non-reasoning OpenAI models apply it. Reasoning models
  (o-series and the gpt-5 family) reject a custom temperature, so `_providers`
  omits it, and Copilot CLI exposes no sampling controls, so it is discarded.
  A run on either is not temperature pinned, and the artifact records no
  provider to tell you which it was (issue #3956).

Logging:
- Structured JSON to stderr per call: `fixture_id`, `variant`, `model_id`,
  `attempt`, `outcome`, `latency_ms`, `tokens_in`, `tokens_out`, `error_category`
- Never logs API keys, request bodies, or full error payloads
"""

from __future__ import annotations

import dataclasses
import json
import os
import random
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol, cast

import _anthropic_api as anthropic_api

# Sibling import; loaded under the same EVAL_DIR sys.path entry that the CLI uses.
import _eval_api_adapter_constants as _constants
import _eval_common
from _anthropic_response import NON_SCOREABLE_TERMINATIONS
from _eval_errors import MalformedProviderMetadataError, SpendCeilingReachedError
from eval_transport.gateway_check import GatewayUnusableError

call_api = anthropic_api.call_api
load_api_key = anthropic_api.load_api_key
ACTIVE_SPEND_CEILING = anthropic_api.ACTIVE_SPEND_CEILING

OutcomeLiteral = Literal["success", "error"]

ERR_RATE_LIMIT: str = _constants.ERR_RATE_LIMIT
ERR_SERVER_ERROR: str = _constants.ERR_SERVER_ERROR
ERR_TIMEOUT: str = _constants.ERR_TIMEOUT
ERR_CLIENT_ERROR: str = _constants.ERR_CLIENT_ERROR
ERR_AUTH: str = _constants.ERR_AUTH
ERR_UNKNOWN: str = _constants.ERR_UNKNOWN
ERR_TOTAL_TIMEOUT: str = _constants.ERR_TOTAL_TIMEOUT
ERR_REFUSAL: str = _constants.ERR_REFUSAL
ERR_TOKEN_LIMIT: str = _constants.ERR_TOKEN_LIMIT
ERR_INCOMPLETE: str = _constants.ERR_INCOMPLETE
DEFAULT_MAX_RETRIES: int = _constants.DEFAULT_MAX_RETRIES
# Response budget per eval call, shared by every transport. Thinking models
# (Claude Sonnet 5 and Opus 5.5 by default, GPT-6 reasoning models) spend
# hidden reasoning tokens from this same budget. At 1024 they sometimes spent
# all of it and returned no text: 9% of Sonnet 5 agent calls and 7% of GPT-6
# Luna agent calls in the 2026-09-24 routing sweep, against 0% for Haiku 4.5,
# which does not think. That scores the budget, not the model.
DEFAULT_MAX_TOKENS: int = 4096
DEFAULT_TOTAL_TIMEOUT_SEC: float = _constants.DEFAULT_TOTAL_TIMEOUT_SEC
_BACKOFF_BASE_SEC: float = _constants.BACKOFF_BASE_SEC
_BACKOFF_MAX_SEC: float = _constants.BACKOFF_MAX_SEC
_HTTP_STATUS_RE = _constants.HTTP_STATUS_RE
_TIMEOUT_HINT: str = _constants.TIMEOUT_HINT
_RATE_LIMIT_HINT: str = _constants.RATE_LIMIT_HINT
_AUTH_HINT_RE = _constants.AUTH_HINT_RE
_SDK_ARGUMENT_MISMATCH_HINT: str = _constants.SDK_ARGUMENT_MISMATCH_HINT
_ALLOWED_LOG_FIELDS: frozenset[str] = _constants.ALLOWED_LOG_FIELDS
_BANNED_LOG_FIELDS: frozenset[str] = _constants.BANNED_LOG_FIELDS


@dataclass(frozen=True)
class APICallResult:
    """Outcome of one (possibly-retried) API call. DESIGN-004 §5.4.

    `tokens_estimated` is True whenever counts did not come from a `usage`
    envelope: the success path's text-length heuristic, and the zeros an
    error path reports without counting. It drives a downstream cost caveat,
    so an absent measurement stays flagged instead of passing as a real zero.
    """

    outcome: OutcomeLiteral
    raw_response: str | None
    tokens_in: int
    tokens_out: int
    latency_ms: float
    error_category: str | None
    attempts: int
    tokens_estimated: bool = True
    system_fingerprint: str | None = None
    termination: str | None = None
    # Measured cache counts from a transport that reports them (OpenAI today),
    # as a plain dict of `OpenAIUsage` fields. None when the transport has none.
    cache_usage: dict[str, int | None] | None = None


def _cache_usage_of(transport: object) -> dict[str, int | None] | None:
    """A transport's `usage` dataclass as a plain dict, or None.

    Only a dataclass instance whose values are non-negative ints or None is
    accepted, so a malformed attribute never reaches the result or the log.
    """
    usage = getattr(transport, "usage", None)
    if usage is None or not dataclasses.is_dataclass(usage) or isinstance(usage, type):
        return None
    fields = dataclasses.asdict(usage)
    for value in fields.values():
        if value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None
    return fields


def _categorize_error(exc: Exception) -> str:
    """Translate a provider RuntimeError into an error_category.

    `_anthropic_api.call_api` raises one of three well-known message shapes
    (see `_anthropic_api.py`): HTTP error, timeout, or other URLError.
    Subprocess-backed providers have no HTTP status at all, so their failures
    are read from text instead. Anything unrecognized falls back to the
    transient default, which retries rather than discarding a sample.

    A status, when the message carries one, outranks any text hint. The HTTP
    error shape appends the sanitized response body, so a 4xx whose body
    happens to say "timed out" would otherwise be read as a timeout and
    retried, contradicting the no-retry rule this module documents for
    non-transient 4xx. Text hints are the fallback for the providers that
    report no status at all, which is the only population they were chosen to
    describe.

    `_SDK_ARGUMENT_MISMATCH_HINT` is checked first among the text hints: an
    SDK rejecting an argument at the Python call boundary carries no HTTP
    status and is deterministic for the installed client, so it is
    `ERR_CLIENT_ERROR` (non-transient), not the transient default a few
    lines below. Left unclassified, it fell through to `ERR_SERVER_ERROR`
    and the adapter retried the identical invalid call three times.

    `GatewayUnusableError` is read by type, before any text: a missing half of
    the pair or a hub that is down is the operator's setup, so a retry repeats it.
    """
    if isinstance(exc, GatewayUnusableError):
        return ERR_CLIENT_ERROR
    message = str(exc)
    match = _HTTP_STATUS_RE.search(message)
    if match is None:
        # No HTTP status. Check the text signals a subprocess provider can
        # give, then treat the rest as a transient network issue.
        if _SDK_ARGUMENT_MISMATCH_HINT in message:
            return ERR_CLIENT_ERROR
        if _TIMEOUT_HINT in message:
            return ERR_TIMEOUT
        if _RATE_LIMIT_HINT in message.lower():
            return ERR_RATE_LIMIT
        if _AUTH_HINT_RE.search(message):
            return ERR_AUTH
        return ERR_SERVER_ERROR
    code = int(match.group(1))
    if code in (401, 403):
        return ERR_AUTH
    if code == 408:
        return ERR_TIMEOUT
    if code == 429:
        return ERR_RATE_LIMIT
    if 500 <= code < 600:
        return ERR_SERVER_ERROR
    if 400 <= code < 500:
        return ERR_CLIENT_ERROR
    return cast(str, ERR_UNKNOWN)


def _reported_category(exc: Exception) -> str:
    """Categorize `exc`, and print the text of a gateway error.

    That text names a host and variables, never a value, and says what to fix.
    Other exception text stays unprinted.

    Returns:
        The category that `_categorize_error` gives.
    """
    if isinstance(exc, GatewayUnusableError):
        print(f"error: {exc}", file=sys.stderr)
    return _categorize_error(exc)


# Retried = transient. Anything else is recorded once and not retried.
_TRANSIENT: frozenset[str] = frozenset({ERR_RATE_LIMIT, ERR_SERVER_ERROR, ERR_TIMEOUT})

# REQ-037 AC-9/Failure Modes: a refusal, a token-limit cutoff, or an
# unrecognized stop reason is a provider outcome, not a transient transport
# failure, so none of the three is in `_TRANSIENT`. Keys mirror
# `NON_SCOREABLE_TERMINATIONS` from `_anthropic_api`.
_TERMINATION_ERROR_CATEGORIES: dict[str, str] = {
    "refusal": ERR_REFUSAL,
    "token_limit": ERR_TOKEN_LIMIT,
    "incomplete": ERR_INCOMPLETE,
}


def _blocked_termination_result(
    *,
    fixture_id: str,
    variant: str,
    run_index: int,
    model_id: str,
    attempt: int,
    latency_ms: float,
    total_latency_ms: float,
    tokens_in: int,
    tokens_out: int,
    termination: str,
    category: str,
    fingerprint: str | None,
) -> APICallResult:
    """Record a refusal, token-limit cutoff, or incomplete stop as an error,
    never a scored answer.

    REQ-037 AC-9. Token and latency figures are the same ones the success
    path would have used; `raw_response` is `None` because the text is not a
    scoreable answer.
    """
    _emit_log(
        {
            "fixture_id": fixture_id,
            "variant": variant,
            "run_index": run_index,
            "model_id": model_id,
            "attempt": attempt,
            "outcome": "error",
            "latency_ms": round(latency_ms, 2),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "error_category": category,
            "termination": termination,
        }
    )
    return APICallResult(
        outcome="error",
        raw_response=None,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=round(total_latency_ms, 2),
        error_category=category,
        attempts=attempt,
        tokens_estimated=True,
        system_fingerprint=fingerprint,
        termination=termination,
    )


def _is_transient(category: str) -> bool:
    return category in _TRANSIENT


def _backoff_delay_seconds(attempt: int) -> float:
    """Exponential backoff with full jitter. attempt is 1-based.

    base * 2^(attempt-1) capped at max, then uniform jitter in [0, capped].
    """
    cap = min(_BACKOFF_BASE_SEC * (2 ** (attempt - 1)), _BACKOFF_MAX_SEC)
    return random.uniform(0.0, cap)


def _emit_log(record: dict[str, object]) -> None:
    """Write a structured JSON log line to stderr.

    The closed field schema enforces DESIGN-004 §5.4. Unknown keys are refused
    before serialization so payload-shaped fields cannot enter stderr by
    caller convention drift.
    """
    unknown = record.keys() - _ALLOWED_LOG_FIELDS
    if unknown:
        banned = unknown & _BANNED_LOG_FIELDS
        detail = f"_emit_log rejected unknown keys: {sorted(unknown)}"
        if banned:
            detail += f" including banned fields: {sorted(banned)}"
        raise ValueError(detail)
    sys.stderr.write(json.dumps(record, sort_keys=True) + "\n")
    sys.stderr.flush()


# Type alias: an injectable transport. Tests pass a fake; production passes
# the wrapper around `_anthropic_api.call_api`. Keeping the seam at the
# constructor avoids monkey-patching.
Transport = Callable[[str, str, str], str]


class _ProviderWithFingerprint(Protocol):
    system_fingerprint: str | None

    def complete(self, **kwargs: object) -> str: ...


class _OpenAIProviderTransport:
    """Non-Anthropic transport. Carries no Messages API stop metadata, so its
    termination is always ``"unknown"`` (REQ-037 Data Model: a non-default
    provider returns text with no stop metadata)."""

    def __init__(
        self,
        provider: _ProviderWithFingerprint,
        *,
        seed: int | None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> None:
        self._provider = provider
        self._seed = seed
        self._max_tokens = max_tokens
        self.system_fingerprint: str | None = None
        self.usage: object | None = None
        self._termination: str = "unknown"

    @property
    def termination(self) -> str:
        """Always ``"unknown"``; a non-default provider carries no Messages
        API stop metadata. Read-only: only `__call__` sets `_termination`."""
        return self._termination

    def __call__(self, prompt: str, model_id: str, system: str) -> str:
        kwargs: dict[str, object] = {
            "messages": [{"role": "user", "content": prompt}],
            "system": system,
            "model": model_id,
            "max_tokens": self._max_tokens,
            "temperature": 0.0,
        }
        if self._seed is not None:
            kwargs["seed"] = self._seed
        # Clear first: a raising call must not leave the previous call's usage.
        self.usage = None
        text = self._provider.complete(**kwargs)
        fingerprint = getattr(self._provider, "system_fingerprint", None)
        self.system_fingerprint = _constants.normalize_fingerprint(fingerprint)
        self.usage = getattr(self._provider, "usage", None)
        return text


class _AnthropicTransport:
    def __init__(
        self, api_key: str, *, seed: int | None, max_tokens: int = DEFAULT_MAX_TOKENS
    ) -> None:
        self._api_key = api_key
        self._seed = seed
        self._max_tokens = max_tokens
        self.system_fingerprint: str | None = None
        self._termination: str | None = None

    @property
    def termination(self) -> str | None:
        """The termination `__call__` read from `call_api`'s metadata, or
        `None` before the first call or after a raise. Read-only: only
        `__call__` sets `_termination`."""
        return self._termination

    def __call__(self, prompt: str, model_id: str, system: str) -> str:
        # Reset before each call: a stale termination from a prior attempt
        # must never be read as this attempt's outcome (REQ-037 Design).
        self._termination = None
        metadata: dict[str, object] = {}
        text = cast(
            str,
            call_api(
                api_key=self._api_key,
                messages=[{"role": "user", "content": prompt}],
                system=system,
                model=model_id,
                max_tokens=self._max_tokens,
                temperature=0.0,
                seed=self._seed,
                metadata=metadata,
            ),
        )
        fingerprint = metadata.get("system_fingerprint")
        self.system_fingerprint = _constants.normalize_fingerprint(fingerprint)
        termination = metadata.get("termination")
        self._termination = termination if isinstance(termination, str) else None
        return text


def _default_transport_factory(
    seed: int | None = None, max_tokens: int = DEFAULT_MAX_TOKENS
) -> Transport:
    """Build the production transport selected by EVAL_PROVIDER.

    The default Anthropic urllib path reads ANTHROPIC_API_KEY once here and
    closes over it. Non-default providers load their own credentials inside
    their provider object, so this adapter never sees those secrets.
    """
    # Provider selection (EVAL_PROVIDER). A non-default provider self-loads
    # its own credential, so do not require ANTHROPIC_API_KEY via
    # load_api_key(). Baseline and variant run on the SAME provider per call
    # (ADR-058 symmetry); temperature=0 is pinned for reproducibility.
    provider = os.environ.get("EVAL_PROVIDER", "").strip()
    from _providers import is_default_anthropic, resolve_provider

    if provider and not is_default_anthropic(provider):
        selected_provider = resolve_provider(provider)
        return _OpenAIProviderTransport(selected_provider, seed=seed, max_tokens=max_tokens)

    api_key = load_api_key()
    return _AnthropicTransport(api_key, seed=seed, max_tokens=max_tokens)


class AnthropicAPIAdapter:
    """Adapter implementing retry + error categorization + redacted logs."""

    def __init__(
        self,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        total_timeout_seconds: float = DEFAULT_TOTAL_TIMEOUT_SEC,
        seed: int | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> None:
        """Raises `ValueError` when `max_tokens` is not a positive int.

        A caller configuration mistake, not a provider failure (mirrors the
        `max_retries` boundary check in `call_model`).
        """
        if type(max_tokens) is not int or max_tokens < 1:
            raise ValueError(f"max_tokens must be an integer >= 1, got {max_tokens!r}")
        # Lazy default: only resolve the API key when the adapter actually
        # needs the production transport. Tests inject `transport` directly.
        self._transport = transport
        self._sleep = sleep
        self._clock = clock
        self._total_timeout_seconds = total_timeout_seconds
        self._seed = seed
        self._max_tokens = max_tokens

    def _resolve_transport(self) -> Transport:
        if self._transport is None:
            self._transport = _default_transport_factory(
                seed=self._seed, max_tokens=self._max_tokens
            )
        return self._transport

    def call_model(
        self,
        prompt: str,
        model_id: str,
        fixture_id: str,
        variant: str,
        run_index: int,
        *,
        system: str = "",
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> APICallResult:
        """Issue one API call (with up to `max_retries` retries on transient errors).

        Raises:
            MalformedProviderMetadataError: The provider returned unreadable metadata.
            SpendCeilingReachedError: The active ceiling blocks the next request.

        For valid inputs, returns `APICallResult` regardless of provider
        outcome, including the case where transport construction itself fails
        (for example, no `ANTHROPIC_API_KEY` available to
        `_default_transport_factory`).
        Construction failure is categorized as `auth` since the production
        transport's only resolve-time dependency is `load_api_key()`.
        Ordinary transport failures return a categorized result. Malformed
        provider metadata raises before retry or logging because retrying the
        same unreadable response shape would misreport a contract violation as
        a provider outage. Logs one structured line per ordinary attempt.

        Raises `ValueError` when `max_retries` is not an integer or is below
        1. That is a caller configuration mistake, not a provider failure, and
        the two must not arrive in the same shape: a returned record saying
        `outcome="error"` with `error_category="unknown"` counts toward the
        provider error total for a call the provider never received
        (issue #4121).
        """
        if type(max_retries) is not int or max_retries < 1:
            raise ValueError(f"max_retries must be an integer >= 1, got {max_retries!r}")
        resolve_start = self._clock()
        try:
            transport = self._resolve_transport()
        except Exception as exc:
            latency_ms = (self._clock() - resolve_start) * 1000.0
            # Best-effort categorization: today the only resolve-time
            # raise is `load_api_key()` raising RuntimeError when no key
            # is configured (or the CWE-22 symlink defense fires). Both
            # are auth-class. Reuse the HTTP-status-aware classifier for
            # any future resolve-time error that happens to carry an
            # HTTP code in its message.
            category = _categorize_error(exc)
            if category in (ERR_SERVER_ERROR, ERR_UNKNOWN):
                # No HTTP signal: the failure is at config-resolution
                # time, which the contract above pins as `auth`.
                category = ERR_AUTH
            _emit_log(
                {
                    "fixture_id": fixture_id,
                    "variant": variant,
                    "run_index": run_index,
                    "model_id": model_id,
                    "attempt": 0,
                    "outcome": "error",
                    "latency_ms": round(latency_ms, 2),
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "error_category": category,
                }
            )
            return APICallResult(
                outcome="error",
                raw_response=None,
                tokens_in=0,
                tokens_out=0,
                latency_ms=round(latency_ms, 2),
                error_category=category,
                attempts=0,
                tokens_estimated=True,
                system_fingerprint=None,
            )
        attempt = 0
        start_total = self._clock()

        while attempt < max_retries:
            attempt += 1
            # Wall-budget guard: if elapsed already exceeds the total budget,
            # do not start another attempt. Logged once and returned as a
            # `timeout_total` error so the operator can distinguish it from
            # per-attempt timeouts.
            elapsed = self._clock() - start_total
            if attempt > 1 and elapsed >= self._total_timeout_seconds:
                # This guard fires before the call, so `attempt` counts one
                # that never happened. Log the completed count so the stderr
                # stream and the returned `attempts` describe the same event.
                completed = attempt - 1
                _emit_log(
                    {
                        "fixture_id": fixture_id,
                        "variant": variant,
                        "run_index": run_index,
                        "model_id": model_id,
                        "attempt": completed,
                        "outcome": "error",
                        "latency_ms": round(elapsed * 1000.0, 2),
                        "tokens_in": 0,
                        "tokens_out": 0,
                        "error_category": ERR_TOTAL_TIMEOUT,
                    }
                )
                return APICallResult(
                    outcome="error",
                    raw_response=None,
                    tokens_in=0,
                    tokens_out=0,
                    latency_ms=round(elapsed * 1000.0, 2),
                    error_category=ERR_TOTAL_TIMEOUT,
                    attempts=completed,
                    tokens_estimated=True,
                    system_fingerprint=None,
                )
            attempt_start = self._clock()
            try:
                raw = transport(prompt, model_id, system)
            except (MalformedProviderMetadataError, SpendCeilingReachedError):
                raise
            except Exception as exc:  # broad on purpose: categorize then decide
                category = _reported_category(exc)
                latency_ms = (self._clock() - attempt_start) * 1000.0
                _emit_log(
                    {
                        "fixture_id": fixture_id,
                        "variant": variant,
                        "run_index": run_index,
                        "model_id": model_id,
                        "attempt": attempt,
                        "outcome": "error",
                        "latency_ms": round(latency_ms, 2),
                        "tokens_in": 0,
                        "tokens_out": 0,
                        "error_category": category,
                    }
                )
                if not _is_transient(category) or attempt >= max_retries:
                    total_latency_ms = (self._clock() - start_total) * 1000.0
                    return APICallResult(
                        outcome="error",
                        raw_response=None,
                        tokens_in=0,
                        tokens_out=0,
                        latency_ms=round(total_latency_ms, 2),
                        error_category=category,
                        attempts=attempt,
                        tokens_estimated=True,
                        system_fingerprint=None,
                    )
                # Transient + budget remaining → backoff and retry, but only
                # if the next attempt + its backoff fits inside the wall
                # budget. Otherwise abort with `timeout_total`.
                backoff = _backoff_delay_seconds(attempt)
                projected = (self._clock() - start_total) + backoff
                if projected >= self._total_timeout_seconds:
                    total_latency_ms = (self._clock() - start_total) * 1000.0
                    _emit_log(
                        {
                            "fixture_id": fixture_id,
                            "variant": variant,
                            "run_index": run_index,
                            "model_id": model_id,
                            "attempt": attempt,
                            "outcome": "error",
                            "latency_ms": round(total_latency_ms, 2),
                            "tokens_in": 0,
                            "tokens_out": 0,
                            "error_category": ERR_TOTAL_TIMEOUT,
                        }
                    )
                    return APICallResult(
                        outcome="error",
                        raw_response=None,
                        tokens_in=0,
                        tokens_out=0,
                        latency_ms=round(total_latency_ms, 2),
                        error_category=ERR_TOTAL_TIMEOUT,
                        attempts=attempt,
                        tokens_estimated=True,
                        system_fingerprint=None,
                    )
                self._sleep(backoff)
                continue

            fingerprint = _eval_common.require_str_or_none(
                getattr(transport, "system_fingerprint", None), "system_fingerprint"
            )
            termination_raw = getattr(transport, "termination", None)
            termination = termination_raw if isinstance(termination_raw, str) else None
            cache_usage = _cache_usage_of(transport)
            # This adapter estimates from text length across transports and
            # marks the result so downstream cost reports carry that caveat.
            latency_ms = (self._clock() - attempt_start) * 1000.0
            total_latency_ms = (self._clock() - start_total) * 1000.0
            tokens_in = _eval_common.estimate_text_tokens(
                prompt
            ) + _eval_common.estimate_text_tokens(system)
            tokens_out = _eval_common.estimate_text_tokens(raw)
            if termination is not None and termination in NON_SCOREABLE_TERMINATIONS:
                return _blocked_termination_result(
                    fixture_id=fixture_id,
                    variant=variant,
                    run_index=run_index,
                    model_id=model_id,
                    attempt=attempt,
                    latency_ms=latency_ms,
                    total_latency_ms=total_latency_ms,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    termination=termination,
                    category=_TERMINATION_ERROR_CATEGORIES[termination],
                    fingerprint=fingerprint,
                )
            _emit_log(
                {
                    "fixture_id": fixture_id,
                    "variant": variant,
                    "run_index": run_index,
                    "model_id": model_id,
                    "attempt": attempt,
                    "outcome": "success",
                    "latency_ms": round(latency_ms, 2),
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "error_category": None,
                    "termination": termination,
                }
            )
            return APICallResult(
                outcome="success",
                raw_response=raw,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                latency_ms=round(total_latency_ms, 2),
                error_category=None,
                attempts=attempt,
                tokens_estimated=True,
                system_fingerprint=fingerprint,
                termination=termination,
                cache_usage=cache_usage,
            )

        # The entry guard pins `max_retries >= 1`, so the loop body runs at
        # least once and every path through it returns. Kept to satisfy the
        # type checker; reaching it means the guard was removed.
        raise AssertionError("retry loop exited without returning a result")
