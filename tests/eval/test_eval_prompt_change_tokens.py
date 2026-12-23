"""Token reporting through the prompt-change eval and its HTTP transport."""

from __future__ import annotations

import io
import json
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.eval.test_eval_prompt_change import eval_mod

if TYPE_CHECKING:
    from urllib.request import Request


@pytest.mark.parametrize("reported_output", [0, 10**400], ids=["reported-zero", "invalid"])
def test_judge_uses_chat_provider_usage(
    monkeypatch: pytest.MonkeyPatch, reported_output: int
) -> None:
    monkeypatch.setenv("EVAL_PROVIDER", "openai")
    reply = '{"verdict": "ROUTE"}'
    provider = SimpleNamespace(
        complete=lambda **_kwargs: reply,
        usage=sys.modules["_http_providers"].OpenAIUsage(
            prompt_tokens=250,
            completion_tokens=reported_output,
            cached_tokens=200,
            cache_write_tokens=None,
        ),
    )
    monkeypatch.setattr("_providers.resolve_provider", lambda _name: provider)

    result = eval_mod.judge_scenario(
        "", "policy", {"desc": "d", "input": "i", "expected_verdict": "ROUTE"}, "fixture"
    )

    expected_output = len(reply) // 4 if reported_output else 0
    expected = ("ROUTE", 250 + expected_output)
    actual = (result["verdict"], result["est_tokens"])
    if actual != expected:
        pytest.fail(f"Expected verdict and reported token count {expected}, got {actual}")


@pytest.mark.parametrize("cache_creation_tokens", [2_000, None])
def test_comparison_counts_tokens_from_all_arms_and_resamples(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cache_creation_tokens: int | None,
) -> None:
    monkeypatch.delenv("EVAL_PROVIDER", raising=False)
    monkeypatch.setattr(eval_mod, "RATE_LIMIT_SLEEP_SEC", 0)
    brief = '{"verdict": "ROUTE"}'
    request_sizes: list[int] = []

    def replay(request: Request, **_kwargs: int) -> io.BytesIO:
        data = request.data
        if not isinstance(data, bytes):
            pytest.fail("Expected a serialized Anthropic request body")
        body = json.loads(data)
        if body["system"] == "x" * 181_000:
            # Anthropic reports uncached input, cache writes and cache reads separately.
            usage = {
                "input_tokens": 100,
                "cache_creation_input_tokens": cache_creation_tokens,
                "cache_read_input_tokens": 43_000,
                "output_tokens": 73,
            }
            text, stop_reason = brief, "end_turn"
        else:
            request_sizes.append(len(body["messages"][0]["content"]))
            usage = {}
            text, stop_reason = "cut off", "max_tokens"
        return io.BytesIO(
            json.dumps(
                {
                    "content": [{"type": "text", "text": text}],
                    "stop_reason": stop_reason,
                    "usage": usage,
                }
            ).encode()
        )

    monkeypatch.setattr("urllib.request.urlopen", replay)
    scenario = {
        "id": "S1",
        "desc": "Check the proposed change",
        "input": "Classify this action",
        "expected_verdict": "ROUTE",
        "verdict_options": ["ROUTE", "DELEGATE"],
    }

    comparison = eval_mod.run_comparison(
        "replay", "x" * 181_000, "short head!!", [scenario], "fixture", 3, base_resamples=2
    )

    # Five base calls used the reported totals. Three unscored head calls
    # lacked usage and used the sizes of the system, user and reply text.
    expected = 5 * (100 + (cache_creation_tokens or 0) + 43_000 + 73)
    expected += 3 * (len("short head!!") // 4 + len("cut off") // 4)
    expected += sum(size // 4 for size in request_sizes)
    expected_stats = {
        "api_calls": 8,
        "unscored": 3,
        "resamples": 2,
        "requests_without_usage": 3,
        "est_tokens": expected,
    }
    actual_stats = {
        "api_calls": comparison["api_calls"],
        "unscored": comparison["after_results"][0]["not_scored_runs"],
        "resamples": comparison["before_results"][0]["resampled_runs"],
        "requests_without_usage": len(request_sizes),
        "est_tokens": comparison["est_tokens"],
    }
    if actual_stats != expected_stats:
        pytest.fail(f"Expected comparison {expected_stats}, got {actual_stats}")
    stderr = capsys.readouterr().err
    if f"Token usage: 8 API calls, ~{expected:,} tokens" not in stderr:
        pytest.fail(f"Runner output omitted the expected token report:\n{stderr}")
