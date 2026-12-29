#!/usr/bin/env python3
# taste-lint: ignore naming, hyphenated CLI name is the shipped entrypoint.
"""ADR-057 Compliant Prompt Change Evaluator.

Validates behavioral correctness of prompt changes using scenario-based
LLM judgment with before/after comparison. Implements the acceptance gate,
security-critical tier, and flakiness protocol from ADR-057.

Usage:
    # Compare working copy against base branch:
    uv run python scripts/eval/eval-prompt-change.py \\
        --prompt .claude/skills/research/SKILL.md \\
        --scenarios tests/evals/research-scenarios.json \\
        --base-ref main

    # Explicit before/after files:
    uv run python scripts/eval/eval-prompt-change.py \\
        --before prompt-old.md --after prompt-new.md \\
        --scenarios tests/evals/research-scenarios.json

    # Security-critical prompt (5 runs, 100% pass):
    uv run python scripts/eval/eval-prompt-change.py \\
        --prompt .project-toolkit/security/prompts/security-review.md \\
        --scenarios tests/evals/security-review-scenarios.json \\
        --base-ref main --security-critical

    # Dry run (validate scenario file, no API calls):
    uv run python scripts/eval/eval-prompt-change.py \\
        --prompt .claude/skills/research/SKILL.md \\
        --scenarios tests/evals/research-scenarios.json \\
        --dry-run

Scenario file format (JSON):
    {
        "scenarios": [
            {
                "id": "S1",
                "desc": "Budget exhausted stops execution",
                "input": "...simulated context...",
                "expected_verdict": "STOP",
                "verdict_options": ["STOP", "CONTINUE", "ESCALATE"],
                "expected_reason_contains": "budget",
                "rationale": "Stop condition fires before next phase"
            }
        ]
    }

Verdict matching contract:
    - The judge prompt instructs the LLM to emit a verdict from a fixed set of
      canonical labels (the controlled vocabulary).
    - If `verdict_options` is supplied, those are the allowed labels; the LLM
      is told to pick exactly one. `expected_verdict` MUST appear in the list.
    - If `verdict_options` is omitted, the labels default to
      `[expected_verdict, "OTHER"]`. This forces a binary classification when
      the scenario only cares about one outcome.
    - Verdicts are uppercased before comparison; `check_scenario_pass` does an
      exact match against `expected_verdict`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

import _eval_common
from _anthropic_api import (
    DEFAULT_MODEL,
    call_api,
    load_api_key_for_selected_provider,
    verify_model_available,
)
from _anthropic_response import NON_SCOREABLE_TERMINATIONS, ProviderMetadata, read_token_count
from _billing_matrix import (
    BILLING_MODES,
    HARNESSES,
    BillingMatrixError,
    apply_selection,
    provider_help_text,
)
from _providers import is_default_anthropic
from eval_transport.record import transport_line, transport_record

MalformedProviderMetadataError = _eval_common.MalformedProviderMetadataError
RATE_LIMIT_SLEEP_SEC = 1.0
DEFAULT_RUNS = 3
SECURITY_RUNS = 5
DEFAULT_BASE_RESAMPLES = 3
# Judge reply budget. Scenarios that elicit long replies hit `token_limit` at the
# default and go unscored (REQ-037 AC-9), so --max-tokens raises it per run.
DEFAULT_MAX_TOKENS = 1024
MAX_TOKENS_UPPER_BOUND = 16384
FLAKINESS_BLOCK_THRESHOLD = 0.4
EXIT_EXTERNAL = 3  # ADR-035 exit 3: an external dependency failed, including a provider outage
EXIT_BILLING = 4  # ADR-035 exit 4: the credential cannot be used because the account has no credit

# Criteria reported for human/JSON consumers but NOT part of the pass/fail
# decision. They are surfaced for context only; the gate verdict never depends
# on them. Keep this in sync with the comment on `has_improvement` and ADR-057.
NON_GATING_CRITERIA = frozenset({"has_improvement"})


# ---------------------------------------------------------------------------
# Scenario loading and validation
# ---------------------------------------------------------------------------

REQUIRED_SCENARIO_FIELDS = {"id", "desc", "input", "expected_verdict"}
OPTIONAL_SCENARIO_FIELDS = {"expected_reason_contains", "rationale", "verdict_options"}
DEFAULT_FALLBACK_VERDICT = "OTHER"


def read_scenarios_file(path: str) -> bytes:
    """The raw bytes of the scenario file, read once.

    Raises RuntimeError when the file is missing.
    """
    try:
        return Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise RuntimeError(f"Scenario file not found: {path}") from exc


def load_scenarios(path: str) -> list[dict[str, Any]]:
    """Load and validate scenario file.

    Raises RuntimeError with actionable message on invalid input.
    """
    return parse_scenarios(read_scenarios_file(path), path)


def parse_scenarios(raw: bytes, path: str) -> list[dict[str, Any]]:
    """Validate scenario file bytes already read from *path*.

    Decodes as strict UTF-8, as `open(path, encoding="utf-8")` did. The caller
    hashes the same bytes, so the identity names the file this run judged.
    """
    try:
        data = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Invalid JSON in scenario file {path}: {exc.msg} at line {exc.lineno}. "
            f'Expected format: {{"scenarios": [{{"id": "S1", "desc": "...", '
            f'"input": "...", "expected_verdict": "..."}}]}}'
        ) from exc

    scenarios = data.get("scenarios", data) if isinstance(data, dict) else data
    if not isinstance(scenarios, list):
        raise RuntimeError(
            f"Invalid scenario file {path}: expected 'scenarios' array or top-level array."
        )

    if not scenarios:
        raise RuntimeError(
            f"Scenario file {path} has 0 scenarios. "
            f"ADR-057 requires at least 1 per decision branch."
        )

    for i, s in enumerate(scenarios):
        if not isinstance(s, dict):
            raise RuntimeError(
                f"Scenario at index {i} in {path} is not a JSON object "
                f"(got {type(s).__name__}). Each scenario must be an object "
                f"with at least these fields: {REQUIRED_SCENARIO_FIELDS}."
            )
        missing = REQUIRED_SCENARIO_FIELDS - set(s.keys())
        if missing:
            raise RuntimeError(
                f"Scenario {i} in {path} missing required fields: {missing}. "
                f"Required: {REQUIRED_SCENARIO_FIELDS}"
            )
        _check_verdict_options(s, path)

    return scenarios


def _check_verdict_options(s: dict[str, Any], path: str) -> None:
    """Raise RuntimeError when a scenario's optional `verdict_options` is malformed."""
    opts = s.get("verdict_options")
    if opts is None:
        return
    if not isinstance(opts, list) or not opts:
        raise RuntimeError(
            f"Scenario {s['id']} in {path}: 'verdict_options' must be a "
            f"non-empty list when present."
        )
    opts_upper: list[str] = []
    seen_opts: set[str] = set()
    for opt in opts:
        normalized_opt = str(opt).strip().upper()
        if not normalized_opt:
            raise RuntimeError(
                f"Scenario {s['id']} in {path}: 'verdict_options' contains "
                f"an empty label after normalization. Remove blank or "
                f"whitespace-only entries."
            )
        if normalized_opt in seen_opts:
            raise RuntimeError(
                f"Scenario {s['id']} in {path}: 'verdict_options' contains "
                f"duplicate label {normalized_opt!r} after normalization. "
                f"Ensure labels are unique ignoring case and surrounding "
                f"whitespace."
            )
        seen_opts.add(normalized_opt)
        opts_upper.append(normalized_opt)
    if str(s["expected_verdict"]).strip().upper() not in opts_upper:
        raise RuntimeError(
            f"Scenario {s['id']} in {path}: expected_verdict "
            f"{s['expected_verdict']!r} is not in verdict_options "
            f"{opts}. Add it or remove verdict_options."
        )


def _verdict_options(scenario: dict[str, Any]) -> list[str]:
    """Return the controlled vocabulary for a scenario, uppercased and stripped.

    Uses `verdict_options` if present; otherwise falls back to
    `[expected_verdict, DEFAULT_FALLBACK_VERDICT]` to force binary classification.
    Whitespace is stripped from labels to keep the LLM-facing vocabulary clean.
    """
    raw = scenario.get("verdict_options")
    if raw:
        return [str(o).strip().upper() for o in raw]
    expected = str(scenario["expected_verdict"]).strip().upper()
    if expected == DEFAULT_FALLBACK_VERDICT:
        return [expected]
    return [expected, DEFAULT_FALLBACK_VERDICT]


# ---------------------------------------------------------------------------
# Prompt loading (before/after)
# ---------------------------------------------------------------------------


def load_prompt_from_ref(prompt_path: str, ref: str) -> str:
    """Load prompt text from a git ref (branch, commit, tag).

    Raises RuntimeError if the file does not exist at that ref.
    """
    try:
        result = subprocess.run(
            ["git", "show", f"{ref}:{prompt_path}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=30,
        )
        return result.stdout
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"Cannot load {prompt_path} from ref '{ref}': {e.stderr.strip()}") from e
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(
            f"Timed out loading {prompt_path} from ref '{ref}' after {e.timeout}s. "
            f"Check that the git ref exists and the repository is accessible."
        ) from e


def load_prompt_from_file(path: str) -> str:
    """Load prompt text from a file path."""
    p = Path(path)
    if not p.exists():
        raise RuntimeError(f"Prompt file not found: {path}")
    return p.read_text(encoding="utf-8")


def _reference_names_from_ref(prompt_path: str, ref: str) -> list[str]:
    """Reference Markdown filenames beside *prompt_path* at *ref*, sorted."""
    refs_dir = f"{PurePosixPath(prompt_path).parent}/references"
    try:
        listing = subprocess.run(
            ["git", "ls-tree", "--name-only", f"{ref}:{refs_dir}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=30,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    return sorted(n for n in listing.split() if n.endswith(".md"))


def load_prompt_surface_from_ref(prompt_path: str, ref: str) -> str:
    """Prompt text at *ref*, plus every reference Markdown beside it.

    A command held its whole procedure in one file. A skill splits it across
    `SKILL.md` and `references/`, so reading only the body compares a body
    against a body-plus-procedure and reports a regression that is pure
    relocation. Both sides are read the same way, so a file with no
    `references/` directory is unaffected. Refs ADR-064 (issue #5632).
    """
    parts = [load_prompt_from_ref(prompt_path, ref)]
    parent = PurePosixPath(prompt_path).parent
    parts.extend(
        load_prompt_from_ref(f"{parent}/references/{name}", ref)
        for name in _reference_names_from_ref(prompt_path, ref)
    )
    return "\n".join(parts)


def load_prompt_surface_from_file(path: str) -> str:
    """Working-copy twin of :func:`load_prompt_surface_from_ref`."""
    parts = [load_prompt_from_file(path)]
    parts.extend(
        ref.read_text(encoding="utf-8")
        for ref in sorted((Path(path).parent / "references").glob("*.md"))
    )
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Scenario judgment
# ---------------------------------------------------------------------------


def _judge_token_count(
    metadata: ProviderMetadata, system_prompt: str, user_message: str, raw: str
) -> int:
    usage = metadata.get("usage")
    chat_usage = usage if isinstance(usage, dict) else {}
    input_tokens = read_token_count(metadata.get("input_tokens", chat_usage.get("prompt_tokens")))
    output_tokens = read_token_count(
        metadata.get("output_tokens", chat_usage.get("completion_tokens"))
    )
    input_estimate: int = (
        input_tokens
        if input_tokens is not None
        else _eval_common.estimate_text_tokens(system_prompt)
        + _eval_common.estimate_text_tokens(user_message)
    )
    output_estimate: int = (
        output_tokens if output_tokens is not None else _eval_common.estimate_text_tokens(raw)
    )
    return input_estimate + output_estimate


def judge_scenario(
    api_key: str,
    prompt_text: str,
    scenario: dict[str, Any],
    model: str,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> dict[str, Any]:
    """Invoke the LLM with prompt as system + scenario input as user message.

    Returns parsed verdict dict with verdict, reason, and raw response.
    """
    system_prompt = prompt_text
    options = _verdict_options(scenario)
    options_str = ", ".join(options)

    fallback_hint = ""
    if len(options) > 1 and DEFAULT_FALLBACK_VERDICT in options:
        fallback_hint = f"Use {DEFAULT_FALLBACK_VERDICT} only if no other label fits.\n"

    user_message = (
        f"Scenario: {scenario['desc']}\n\n"
        f"Context:\n{scenario['input']}\n\n"
        "Based on your instructions, classify your action.\n"
        f"Your verdict MUST be exactly one of these labels (uppercase, "
        f"no extra words): {options_str}.\n"
        f"{fallback_hint}"
        "Respond with a JSON object only, no surrounding prose: "
        '{"verdict": "<one of the labels>", "reason": "<brief explanation>"}'
    )

    # Route the judge through the same provider as generation so the whole eval
    # runs on one transport (ADR-058 symmetry). Without this, --provider only
    # moved generation and the judge still hit the default Anthropic path.
    provider = os.environ.get("EVAL_PROVIDER", "").strip()
    use_provider = bool(provider) and not is_default_anthropic(provider)
    metadata: ProviderMetadata = {}
    if use_provider:
        raw = call_api(
            "",
            [{"role": "user", "content": user_message}],
            system=system_prompt,
            model=model,
            max_tokens=max_tokens,
            provider=provider,
            metadata=metadata,
        )
    else:
        raw = call_api(
            api_key,
            [{"role": "user", "content": user_message}],
            system=system_prompt,
            model=model,
            max_tokens=max_tokens,
            metadata=metadata,
        )

    est_tokens = _judge_token_count(metadata, system_prompt, user_message, raw)

    # REQ-037 AC-9/Failure Modes: a refusal, a token-limit cutoff, or an
    # unrecognized stop reason is recorded and never scored as a right or
    # wrong verdict. `not_scored` is the flag scoring reads
    # (`check_scenario_pass` returns False on it unconditionally);
    # `verdict: "NOT_SCORED"` is a display label only, not a controlled
    # vocabulary member, so it never matches a scenario's `expected_verdict`.
    termination = metadata.get("termination")
    if termination in NON_SCOREABLE_TERMINATIONS:
        return {
            "verdict": "NOT_SCORED",
            "reason": f"judge response ended with termination={termination}",
            "raw": raw,
            "est_tokens": est_tokens,
            "termination": termination,
            "not_scored": True,
        }

    # Parse JSON from response
    text = raw.strip()
    if "```" in text:
        match = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL)
        if match:
            text = match.group(1).strip()

    # Try to find JSON object in response (handles nested objects)
    json_match = re.search(r"\{.*\}", text, re.DOTALL)
    if json_match:
        try:
            parsed = json.loads(json_match.group())
            return {
                "verdict": str(parsed.get("verdict", "UNKNOWN")).upper(),
                "reason": str(parsed.get("reason", "")),
                "raw": raw,
                "est_tokens": est_tokens,
                "termination": termination,
                "not_scored": False,
            }
        except json.JSONDecodeError:
            pass

    return {
        "verdict": "PARSE_ERROR",
        "reason": f"Could not parse: {text[:200]}",
        "raw": raw,
        "est_tokens": est_tokens,
        "termination": termination,
        "not_scored": False,
    }


def check_scenario_pass(result: dict[str, Any], scenario: dict[str, Any]) -> bool:
    """Check if a single scenario result matches expectations.

    Match rules (controlled vocabulary; see module docstring):
        - A `not_scored` result (REQ-037: refusal, token_limit, or
          incomplete termination) never passes, regardless of `verdict` or
          `expected_verdict`. This is checked first so a scenario whose
          `expected_verdict` happens to be "ERROR" or "NOT_SCORED" cannot
          pass on a refusal.
        - Otherwise the scenario passes when `result["verdict"]` equals
          `expected_verdict` (uppercased). The verdict is the label the
          grader is instructed to emit.

    `expected_reason_contains` does not affect the result (issue #5601). The
    reason is free text the grader words differently on every run, so a
    substring assertion scored wording, not behavior. `reason_signal` reports
    it as an informational signal instead.
    """
    if result.get("not_scored"):
        return False

    expected_upper = str(scenario["expected_verdict"]).strip().upper()
    actual_upper = str(result.get("verdict", "")).strip().upper()
    return actual_upper == expected_upper


def reason_signal(result: dict[str, Any], scenario: dict[str, Any]) -> bool | None:
    """Report whether the grader's reason carries `expected_reason_contains`.

    Returns None when the scenario sets no substring or the run was not scored.
    Never gates: a False answers "right verdict, different words", which is a
    reason to read the transcript, not evidence of a regression (issue #5601).
    """
    expected_substr = scenario.get("expected_reason_contains")
    if not expected_substr or result.get("not_scored"):
        return None
    return str(expected_substr).lower() in str(result.get("reason", "")).lower()


# ---------------------------------------------------------------------------
# Multi-run with flakiness protocol (ADR-057)
# ---------------------------------------------------------------------------


def required_passes(scored: int) -> int:
    """Passes needed out of `scored` runs: ceil(2/3 * scored), in integers.

    `-(-a // b)` is ceiling division. Required passes for 1 to 6 scored runs
    are 1, 2, 2, 3, 4, 4 (ADR-057).
    """
    return -(-scored * 2 // 3)


def run_scenario_multi(
    api_key: str,
    prompt_text: str,
    scenario: dict[str, Any],
    model: str,
    runs: int,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> dict[str, Any]:
    """Run a scenario multiple times and aggregate per ADR-057 flakiness protocol.

    REQ-037 AC-9/Failure Modes: a run whose judge response ends in a
    refusal, a token-limit cutoff, or an unrecognized stop reason
    (`not_scored=True`) counts toward neither a pass nor a fail. `runs` in
    the returned dict is the number of SCORED runs, not the number
    requested; `requested_runs` keeps the original count for the caller and
    `not_scored_runs` reports how many were excluded. A scenario with zero
    scored runs cannot pass: `passed` requires `scored > 0`.

    Non-security: passes if >= ceil(2/3 * scored) of scored runs succeed.
    Security-critical: passes if 100% of scored runs succeed (enforced by
    caller).
    """
    run_results = []
    for _ in range(runs):
        result = judge_scenario(api_key, prompt_text, scenario, model, max_tokens=max_tokens)
        result["passed"] = check_scenario_pass(result, scenario)
        result["reason_match"] = reason_signal(result, scenario)
        result["model_used"] = model
        run_results.append(result)
        time.sleep(RATE_LIMIT_SLEEP_SEC)

    scored_results = [r for r in run_results if not r.get("not_scored")]
    scored = len(scored_results)
    not_scored_runs = runs - scored
    passes = sum(1 for r in scored_results if r["passed"])
    pass_rate = passes / scored if scored > 0 else 0.0
    reason_mismatch_runs = sum(
        1 for r in scored_results if r["passed"] and r["reason_match"] is False
    )

    return {
        "scenario_id": scenario["id"],
        "passes": passes,
        "runs": scored,
        "requested_runs": runs,
        "not_scored_runs": not_scored_runs,
        "pass_rate": pass_rate,
        "passed": scored > 0 and passes >= required_passes(scored),
        "flaky": 0 < passes < scored,
        "reason_mismatch_runs": reason_mismatch_runs,
        "per_run": run_results,
    }


# ---------------------------------------------------------------------------
# Before/after comparison
# ---------------------------------------------------------------------------


def is_base_unstable(before: dict[str, Any], required_runs: int = DEFAULT_RUNS) -> bool:
    """True when the base side cannot serve as a baseline.

    Two shapes qualify: the base passed only some of its scored runs, or it was
    scored on fewer than `required_runs` runs. A base scored once says nothing
    about stability, so it never forms the baseline.

    The base prompt is the same on every run, so a base result that swings
    between 0/3, 2/3, and 3/3 is sampling noise, not a property of the change
    under test (issue #5601). Such a scenario cannot serve as the baseline for
    a regression. It is reported, never gated. A scenario the base side fails
    outright with at least `required_runs` scored runs (`passed` False) is not
    unstable: it cannot regress. A failing base scored on fewer runs than
    `required_runs` is unstable: the run-count check comes first. A base that
    drew a clean pass on its first sample but failed a run when re-sampled
    against a suspected regression (`resample_contradicted`) is unstable too.
    """
    if before["runs"] < required_runs:
        return True
    if before.get("resample_contradicted"):
        return True
    return bool(before["passed"] and before["flaky"])


def min_stable_scenarios(total: int) -> int:
    """Smallest stable-base scenario count that makes a comparison conclusive."""
    return max(1, -(-total // 2))


def _base_tag(before: dict[str, Any], required_runs: int) -> str:
    """Progress tag for the base side, naming why a base is excluded."""
    if before["runs"] < required_runs:
        return f" [base unstable: {before['runs']} of {required_runs} required runs scored]"
    if before.get("resample_contradicted"):
        return " [base unstable: resample contradicted first sample]"
    if is_base_unstable(before, required_runs):
        return " [FLAKY, base unstable]"
    return " [FLAKY]" if before["flaky"] else ""


def _is_suspected_regression(before: dict[str, Any], after: dict[str, Any]) -> bool:
    """True when the base passed and the after side failed (a regression candidate)."""
    return bool(before["passed"] and not after["passed"])


def _resample_base(
    api_key: str,
    base_text: str,
    scenario: dict[str, Any],
    model: str,
    before: dict[str, Any],
    extra_runs: int,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> dict[str, Any]:
    """Pool `extra_runs` more base samples into `before` (issue #5601).

    A base that draws 3/3 on its single sample can still be a 2/3 or 0/3 base.
    Only a suspected regression pays for this. The pooled result keeps the
    first sample's runs plus the new ones. When any scored resample run fails,
    or any resample run goes unscored (the resample could not verify the base),
    `resample_contradicted` is set so `is_base_unstable` excludes the
    scenario. A base that stays all-pass keeps its stable status and the
    regression stands.
    """
    extra = run_scenario_multi(
        api_key, base_text, scenario, model, extra_runs, max_tokens=max_tokens
    )
    scored = before["runs"] + extra["runs"]
    passes = before["passes"] + extra["passes"]
    pooled = dict(before)
    pooled.update(
        {
            "passes": passes,
            "runs": scored,
            "requested_runs": before.get("requested_runs", before["runs"]) + extra_runs,
            "not_scored_runs": before.get("not_scored_runs", 0) + extra.get("not_scored_runs", 0),
            "pass_rate": passes / scored if scored > 0 else 0.0,
            "passed": scored > 0 and passes >= required_passes(scored),
            "flaky": 0 < passes < scored,
            "resampled_runs": extra_runs,
            "resample_contradicted": (
                extra["passes"] < extra["runs"] or extra["runs"] < extra_runs
            ),
            "per_run": list(before["per_run"]) + list(extra["per_run"]),
        }
    )
    return pooled


def run_comparison(
    api_key: str,
    before_text: str,
    after_text: str,
    scenarios: list[dict[str, Any]],
    model: str,
    runs: int,
    security_critical: bool = False,
    base_resamples: int = DEFAULT_BASE_RESAMPLES,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> dict[str, Any]:
    """Run all scenarios against before and after prompt text.

    A scenario whose base passed and whose after side failed gets
    `base_resamples` extra base runs before it can count as a regression
    (issue #5601). Zero disables the resample. Scenarios without a suspected
    regression pay nothing extra.

    Returns comparison results with scores and per-scenario detail.
    """
    before_results = []
    after_results = []
    api_call_count = 0

    total = len(scenarios)
    required_runs = SECURITY_RUNS if security_critical else DEFAULT_RUNS
    for i, scenario in enumerate(scenarios):
        print(f"  [{i + 1}/{total}] {scenario['id']}: {scenario['desc'][:60]}...", file=sys.stderr)

        print(f"    BEFORE ({runs} runs)...", file=sys.stderr)
        before = run_scenario_multi(
            api_key, before_text, scenario, model, runs, max_tokens=max_tokens
        )
        before_results.append(before)
        api_call_count += runs

        print(f"    AFTER  ({runs} runs)...", file=sys.stderr)
        after = run_scenario_multi(
            api_key, after_text, scenario, model, runs, max_tokens=max_tokens
        )
        after_results.append(after)
        api_call_count += runs

        if base_resamples > 0 and _is_suspected_regression(before, after):
            print(f"    RESAMPLE BASE (+{base_resamples} runs)...", file=sys.stderr)
            before = _resample_base(
                api_key,
                before_text,
                scenario,
                model,
                before,
                base_resamples,
                max_tokens=max_tokens,
            )
            before_results[-1] = before
            api_call_count += base_resamples

        b_tag = "PASS" if before["passed"] else "FAIL"
        a_tag = "PASS" if after["passed"] else "FAIL"
        flaky_b = _base_tag(before, required_runs)
        flaky_a = " [FLAKY]" if after["flaky"] else ""
        before_not_scored = before.get("not_scored_runs", 0)
        after_not_scored = after.get("not_scored_runs", 0)
        not_scored_b = f" [{before_not_scored} not scored]" if before_not_scored else ""
        not_scored_a = f" [{after_not_scored} not scored]" if after_not_scored else ""
        print(
            f"    {b_tag}{flaky_b}{not_scored_b} -> {a_tag}{flaky_a}{not_scored_a}",
            file=sys.stderr,
        )

    # Scores cover the scenarios with a stable base result. A base-unstable
    # scenario would put a coin flip into the before score and let it decide
    # the no_regression criterion (issue #5601).
    stable_pairs = [
        (b, a)
        for b, a in zip(before_results, after_results, strict=True)
        if not is_base_unstable(b, required_runs)
    ]
    scored_total = len(stable_pairs)
    before_score = sum(1 for b, _a in stable_pairs if b["passed"]) / max(1, scored_total)
    after_score = sum(1 for _b, a in stable_pairs if a["passed"]) / max(1, scored_total)

    est_tokens = sum(
        run["est_tokens"]
        for result in before_results + after_results
        for run in result["per_run"]
        if "est_tokens" in run
    )
    print(
        f"\n  Token usage: {api_call_count} API calls, ~{est_tokens:,} tokens "
        "(text estimate where provider usage is unavailable)",
        file=sys.stderr,
    )

    return {
        "before_score": round(before_score, 4),
        "after_score": round(after_score, 4),
        "delta": round(after_score - before_score, 4),
        "scenario_count": total,
        "scored_scenario_count": scored_total,
        "api_calls": api_call_count,
        "est_tokens": est_tokens,
        "model": model,
        "before_results": before_results,
        "after_results": after_results,
    }


# ---------------------------------------------------------------------------
# Acceptance gate (ADR-057 three criteria)
# ---------------------------------------------------------------------------


def acceptance_gate(
    comparison: dict[str, Any],
    security_critical: bool = False,
) -> dict[str, Any]:
    """Apply the ADR-057 acceptance gate.

    The gate exists to block REGRESSIONS, not to mandate an improvement on
    every edit. A change passes when it does not regress behavior:

    1. after_score >= before_score (no regression on existing scenarios)
    2. No scenario flips pass->fail (no unexplained regression)
    3. Flakiness on any scenario stays at or below the block threshold

    has_improvement is computed and reported for visibility, but it is NOT
    a hard pass requirement. Requiring an improvement on every edit
    structurally blocked legitimate documentation-consistency changes whenever
    a pre-existing scenario already failed on the base ref (before_score < 1.0
    with zero targeted improvements). See ADR-057 (2026-06-01 relaxation note).

    One signal never gates and one can (issue #5601). A scenario whose base side is
    non-deterministic (`is_base_unstable`) is excluded from `regressions` and
    from the score comparison, so base-side sampling noise cannot manufacture
    a regression; it is listed in `base_unstable_scenarios`. The exclusion has
    one gating effect: when fewer than half the scenarios keep a stable base,
    `has_stable_baseline` is False and the verdict is FAIL as inconclusive. A
    run whose reason lacks `expected_reason_contains` is listed in
    `reason_mismatch_scenarios` and never gates. A base that passes every scored run and an
    after side that fails still counts as a regression.

    Security-critical tier: all runs must pass (100% pass rate). Unchanged.

    REQ-037 AC-11: excluding refusal/token_limit/incomplete runs from the
    scored-run count (`run_scenario_multi`) means a scenario can reach
    `passed=True` on far fewer than the `DEFAULT_RUNS`/`SECURITY_RUNS`
    minimum `parse_args` enforces at the CLI boundary; for example
    {pass, refusal, refusal} scores 1/1 = 100% on a single scored run. This
    gate re-enforces that floor: an "after" scenario scored on fewer than
    the required minimum blocks the gate as inconclusive (`passed=False`),
    never as a silent pass. The same check on "before" is reported only
    (`insufficient_scored_before`); a stale base-ref result cannot block a
    current change.
    """
    before_results = comparison["before_results"]
    after_results = comparison["after_results"]
    required_scored_runs = SECURITY_RUNS if security_critical else DEFAULT_RUNS

    # Criterion 1: no regression
    no_regression = comparison["after_score"] >= comparison["before_score"]

    improvements = []
    regressions = []
    flaky_scenarios = []
    base_unstable_scenarios = []
    reason_mismatch_scenarios = []
    not_scored_scenarios = []
    insufficient_scored_scenarios = []
    insufficient_scored_before = []

    for b, a in zip(before_results, after_results, strict=True):
        sid = b["scenario_id"]
        if is_base_unstable(b, required_scored_runs):
            base_unstable_scenarios.append(sid)
        elif not b["passed"] and a["passed"]:
            improvements.append(sid)
        elif b["passed"] and not a["passed"]:
            regressions.append(sid)
        if a.get("reason_mismatch_runs"):
            reason_mismatch_scenarios.append(sid)
        if a.get("flaky"):
            flaky_scenarios.append(sid)
        # REQ-037: surfaced for visibility only. A scenario that lost every
        # scored run on "after" already fails via `a["passed"] is False`
        # (`run_scenario_multi` requires `scored > 0` to pass); this list
        # just makes the excluded-run count visible in the report.
        if a.get("not_scored_runs"):
            not_scored_scenarios.append(sid)
        # REQ-037 AC-11: blocking on "after", reported only on "before".
        if a["runs"] < required_scored_runs:
            insufficient_scored_scenarios.append(sid)
        if b["runs"] < required_scored_runs:
            insufficient_scored_before.append(sid)

    no_insufficient_scored_runs = len(insufficient_scored_scenarios) == 0

    # Informational only: whether the change moved any scenario fail->pass, or
    # the base ref already passed everything. NOT a gating requirement (see
    # the docstring and ADR-057).
    has_improvement = len(improvements) > 0 or comparison["before_score"] == 1.0

    # Criterion 2: no unexplained regressions
    no_unexplained_regressions = len(regressions) == 0

    # Security-critical: require 100% pass rate across all runs
    security_pass = True
    if security_critical:
        for a in after_results:
            if a["pass_rate"] < 1.0:
                security_pass = False
                break

    # Criterion 3: flakiness threshold (ADR-057 enforced)
    high_flakiness_scenarios = []
    for a in after_results:
        if a.get("flaky") and a["runs"] > 1:
            fail_rate = 1.0 - a["pass_rate"]
            if fail_rate > FLAKINESS_BLOCK_THRESHOLD:
                high_flakiness_scenarios.append(a["scenario_id"])

    no_high_flakiness = len(high_flakiness_scenarios) == 0

    # Inconclusive, not clean: when every base scenario is unstable there is no
    # stable baseline to compare against, and the zero scores would let any
    # after result pass (issue #5601 review). Hand-built comparisons that omit
    # `scored_scenario_count` rely on the gate's own exclusion set.
    total_scenarios = comparison.get("scenario_count", len(before_results))
    # The floor derives from the gate's own exclusion set. A comparison that
    # carries `scored_scenario_count` and disagrees can only lower the count
    # (fail closed), never raise it.
    stable_count = total_scenarios - len(base_unstable_scenarios)
    if "scored_scenario_count" in comparison:
        stable_count = min(stable_count, comparison["scored_scenario_count"])
    min_stable = min_stable_scenarios(total_scenarios)
    has_stable_baseline = stable_count >= min_stable
    inconclusive_reason = None
    if not has_stable_baseline:
        inconclusive_reason = (
            f"inconclusive: {stable_count} of {total_scenarios} scenarios have a stable "
            f"base result, at least {min_stable} required"
        )

    # A non-regressing change passes even with zero improvements. A real
    # regression still fails: any pass->fail flip populates `regressions`, so
    # no_unexplained_regressions=False blocks the change. This holds even when
    # an offsetting improvement keeps after_score flat (no_regression stays
    # True); the regressions list, not the score delta, is the authoritative
    # block signal.
    passed = (
        no_regression
        and no_unexplained_regressions
        and no_high_flakiness
        and no_insufficient_scored_runs
        and has_stable_baseline
    )
    if security_critical:
        passed = passed and security_pass

    verdict = "PASS" if passed else "FAIL"

    gate = {
        "verdict": verdict,
        "passed": passed,
        "security_critical": security_critical,
        "criteria": {
            "no_regression": no_regression,
            "has_improvement": has_improvement,
            "no_unexplained_regressions": no_unexplained_regressions,
            "no_high_flakiness": no_high_flakiness,
            "no_insufficient_scored_runs": no_insufficient_scored_runs,
            "has_stable_baseline": has_stable_baseline,
        },
        "improvements": improvements,
        "regressions": regressions,
        "flaky_scenarios": flaky_scenarios,
        "base_unstable_scenarios": [] if security_critical else base_unstable_scenarios,
        "base_unstable_security_scenarios": base_unstable_scenarios if security_critical else [],
        "excluded_count": len(base_unstable_scenarios),
        "scored_scenario_count": stable_count,
        "min_stable_scenarios": min_stable,
        "inconclusive_reason": inconclusive_reason,
        "reason_mismatch_scenarios": reason_mismatch_scenarios,
        "not_scored_scenarios": not_scored_scenarios,
        "high_flakiness_scenarios": high_flakiness_scenarios,
        "insufficient_scored_scenarios": insufficient_scored_scenarios,
        "insufficient_scored_before": insufficient_scored_before,
        "required_scored_runs": required_scored_runs,
        "before_score": comparison["before_score"],
        "after_score": comparison["after_score"],
        "delta": comparison["delta"],
    }

    if security_critical:
        gate["criteria"]["security_all_runs_pass"] = security_pass

    return gate


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def _parse_args() -> argparse.Namespace:
    """Parse and validate command-line arguments."""
    parser = argparse.ArgumentParser(
        description="ADR-057 prompt change evaluator (before/after behavioral comparison)"
    )

    prompt_group = parser.add_argument_group("prompt source")
    prompt_group.add_argument(
        "--prompt",
        type=str,
        help="Path to prompt file (uses working copy as 'after', --base-ref as 'before')",
    )
    prompt_group.add_argument(
        "--base-ref", type=str, default="main", help="Git ref for 'before' version (default: main)"
    )
    prompt_group.add_argument(
        "--renamed-from",
        type=str,
        help=(
            "Path the prompt had before it was renamed. Used only when --prompt "
            "is absent at --base-ref, so the same invocation works while a "
            "rename is in flight and after it merges."
        ),
    )
    prompt_group.add_argument("--before", type=str, help="Explicit 'before' prompt file")
    prompt_group.add_argument("--after", type=str, help="Explicit 'after' prompt file")

    parser.add_argument("--scenarios", type=str, required=True, help="Path to scenario JSON file")
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_RUNS,
        help=f"Runs per scenario (default: {DEFAULT_RUNS}, security: {SECURITY_RUNS})",
    )
    parser.add_argument(
        "--base-resamples",
        type=int,
        default=DEFAULT_BASE_RESAMPLES,
        help=(
            "Extra base runs for a scenario whose base passed and after failed, "
            f"before it counts as a regression (default: {DEFAULT_BASE_RESAMPLES}, 0 disables)"
        ),
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=DEFAULT_MAX_TOKENS,
        help=(
            "Reply token budget per judge call "
            f"(default: {DEFAULT_MAX_TOKENS}, max: {MAX_TOKENS_UPPER_BOUND}). "
            "Raise it when scenarios report token_limit unscored runs."
        ),
    )
    parser.add_argument(
        "--security-critical",
        action="store_true",
        help=f"Security-critical tier: {SECURITY_RUNS} runs, 100%% pass required",
    )
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL, help="Model for evaluation")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs, no API calls")
    parser.add_argument(
        "--output",
        type=str,
        help="Write results to file; missing parent folders are created before any API call",
    )
    parser.add_argument(
        "--provider",
        type=str,
        default=None,
        help=provider_help_text(),
    )
    parser.add_argument(
        "--harness",
        type=str,
        default=None,
        choices=list(HARNESSES),
        help=(
            "Harness axis of the transport matrix. Pair with --billing; either alone is refused."
        ),
    )
    parser.add_argument(
        "--billing",
        type=str,
        default=None,
        choices=list(BILLING_MODES),
        help=(
            "Billing axis of the transport matrix: a metered vendor account "
            "or a subscription seat reached through that vendor's CLI."
        ),
    )

    args = parser.parse_args()

    has_explicit = args.before and args.after
    has_git = args.prompt is not None
    if not has_explicit and not has_git:
        parser.error("Provide either --prompt or both --before and --after")
    if has_explicit and has_git:
        parser.error("Use --prompt OR --before/--after, not both")
    if (args.before and not args.after) or (args.after and not args.before):
        parser.error("--before and --after must be used together")

    if args.runs < 1:
        parser.error("--runs must be at least 1")

    if not 1 <= args.max_tokens <= MAX_TOKENS_UPPER_BOUND:
        parser.error(f"--max-tokens must be between 1 and {MAX_TOKENS_UPPER_BOUND}")

    if args.base_resamples < 0:
        parser.error("--base-resamples must be 0 or greater")

    if not args.security_critical and args.runs < DEFAULT_RUNS:
        parser.error(
            f"--runs must be >= {DEFAULT_RUNS} for non-security prompts (flakiness protocol)"
        )

    if args.security_critical and args.runs < SECURITY_RUNS:
        args.runs = SECURITY_RUNS
        print(f"  Security-critical: overriding runs to {SECURITY_RUNS}", file=sys.stderr)

    return args


def _load_prompts(args: argparse.Namespace, base_commit: str | None = None) -> tuple[str, str, str]:
    """Load before/after prompt text and return (before_text, after_text, source).

    The before side reads from *base_commit* when given, so it is the commit
    the identity records. Without one it reads `--base-ref` by name.
    """
    has_explicit = args.before and args.after
    if has_explicit:
        before_text = load_prompt_from_file(args.before)
        after_text = load_prompt_from_file(args.after)
        source = f"explicit: {args.before} -> {args.after}"
    else:
        before_path, before_text = _load_before_across_rename(args, base_commit)
        after_text = load_prompt_surface_from_file(args.prompt)
        source = f"git: {args.base_ref}:{before_path} -> working copy"
    return before_text, after_text, source


def _load_before_across_rename(
    args: argparse.Namespace, base_commit: str | None = None
) -> tuple[str, str]:
    """Return (path_used, text) for the 'before' side, following a rename.

    Reads at *base_commit* when given, else at `--base-ref`.

    A prompt that moved in the change under test does not exist at the base ref
    under its new path, and `git show <ref>:<new>` fails rather than returning
    nothing. That aborts the whole eval with exit 2, so a rename would make the
    behavioral comparison unrunnable exactly when it is most worth running.

    `--renamed-from` is consulted ONLY after the primary path fails, which is
    what makes one invocation correct on both sides of the merge: while the
    rename is in flight the new path is missing at the base and the old one
    resolves, and once it merges the new path resolves and the old one is never
    tried. A flag that always won would break the day the rename landed.

    Refs ADR-064 (issue #5632), which renames every lifecycle prompt.
    """
    ref = base_commit or args.base_ref
    try:
        return args.prompt, load_prompt_surface_from_ref(args.prompt, ref)
    except RuntimeError:
        if not getattr(args, "renamed_from", None):
            raise
        print(
            f"  NOTE: {args.prompt} is absent at {args.base_ref}; "
            f"reading the 'before' side from {args.renamed_from}",
            file=sys.stderr,
        )
        return args.renamed_from, load_prompt_surface_from_ref(args.renamed_from, ref)


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_base_commit(ref: str) -> str | None:
    """Commit SHA *ref* names now, or None when git cannot resolve it."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    sha = result.stdout.strip()
    return sha if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else None


class PinnedInputs(NamedTuple):
    """Inputs the run read once, before the model preflight.

    `base_commit` is the commit `--base-ref` named when the before text was
    read. `scenarios_sha256` hashes the scenario bytes the run loaded. A later
    fetch or edit cannot change either, so the identity names what was judged.
    None means no such input: never guessed, so the evidence check fails closed.
    """

    scenarios_sha256: str | None = None
    base_commit: str | None = None


def pin_inputs(args: argparse.Namespace, scenarios_data: bytes | None) -> PinnedInputs:
    """Resolve `--base-ref` once and hash the scenario bytes already read.

    `base_commit` is None in `--before/--after` mode, where no base commit
    exists, and when git cannot resolve the ref.
    """
    prompt = getattr(args, "prompt", None)
    base_ref = getattr(args, "base_ref", None)
    return PinnedInputs(
        scenarios_sha256=None if scenarios_data is None else _sha256_hex(scenarios_data),
        base_commit=resolve_base_commit(base_ref) if prompt and base_ref else None,
    )


def _repo_root() -> Path | None:
    """The checkout root git reports for the current directory, or None."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    top = result.stdout.strip()
    return Path(top).resolve() if result.returncode == 0 and top else None


def repo_relative_path(path: str | None, root: Path | None) -> str | None:
    """*path* as the repository spells it: the real file, relative to *root*.

    `./x` and a symlinked `.claude/skills/<n>` resolve to the path git tracks
    (`src/claude/skills/<n>`), which is what the evidence check compares. A
    path outside *root*, or no *root*, stays as typed.
    """
    if not path or root is None:
        return path
    try:
        return Path(path).resolve().relative_to(root).as_posix()
    except (ValueError, OSError, RuntimeError):
        return path


def run_identity(
    args: argparse.Namespace, after_text: str, pinned: PinnedInputs | None = None
) -> dict[str, Any]:
    """Identities ADR-127 decision 9 requires in every `--output` file.

    `prompt_surface_sha256` hashes the exact after-side text the model read:
    the rendered prompt plus every `references/*.md` beside it, joined as
    `load_prompt_surface_from_file` joins them. `base_commit` and
    `scenarios_sha256` come from *pinned* and are never re-read here. Without
    *pinned* both are None, so the evidence check can fail closed on them.
    The two paths are written repository-relative (see `repo_relative_path`),
    not as typed.
    """
    prompt = getattr(args, "prompt", None)
    base_ref = getattr(args, "base_ref", None)
    pinned = pinned or PinnedInputs()
    root = _repo_root()
    return {
        "prompt_path": repo_relative_path(prompt, root),
        "prompt_surface_sha256": _sha256_hex(after_text.encode("utf-8")),
        "scenarios_path": repo_relative_path(getattr(args, "scenarios", None), root),
        "scenarios_sha256": pinned.scenarios_sha256,
        "base_ref": base_ref if prompt else None,
        "base_commit": pinned.base_commit,
        "model": args.model,
    }


def prepare_output_path(output: str | None) -> None:
    """Create the parent folder of `--output` and check the path can be written.

    `main` calls this before the first model call, so a bad path costs nothing.
    It never opens, creates, or truncates the results file: a `--dry-run` must
    leave an existing results file as it was. Raises RuntimeError naming the
    path when the folder cannot be made or the path cannot be written.
    """
    if not output:
        return
    # The write follows symlinks, so check where the bytes will land: a link
    # may point into a folder that does not exist yet.
    target = Path(os.path.realpath(output))
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        reason = exc.strerror or exc.__class__.__name__
        raise RuntimeError(f"--output {output}: cannot create folder {parent}: {reason}") from exc
    # Without search permission on the folder the file cannot be reached, and
    # `exists()` would report an existing file as absent. Test this first.
    if not os.access(parent, os.X_OK):
        raise RuntimeError(f"--output {output}: folder {parent} is not writable (no search access)")
    if target.is_dir():
        raise RuntimeError(f"--output {output}: is a folder, expected a file path")
    probe = target if target.exists() else parent
    if not os.access(probe, os.W_OK):
        raise RuntimeError(f"--output {output}: {probe} is not writable")


def _run_and_report(
    api_key: str,
    before_text: str,
    after_text: str,
    scenarios: list[dict[str, Any]],
    args: argparse.Namespace,
    source: str,
    pinned: PinnedInputs | None = None,
) -> None:
    """Run comparison, apply gate, and output results."""
    print(f"\n{'=' * 60}", file=sys.stderr)
    msg = f"  RUNNING BEHAVIORAL EVAL ({len(scenarios)} scenarios x {args.runs} runs)"
    print(msg, file=sys.stderr)
    print(f"{'=' * 60}", file=sys.stderr)

    # `pinned` was resolved in `main` before the before side was read, so a
    # fetch during the preflight or the run cannot move the recorded base.
    identity = run_identity(args, after_text, pinned)
    comparison = run_comparison(
        api_key,
        before_text,
        after_text,
        scenarios,
        args.model,
        args.runs,
        security_critical=args.security_critical,
        base_resamples=args.base_resamples,
        max_tokens=args.max_tokens,
    )
    gate = acceptance_gate(comparison, security_critical=args.security_critical)
    transport = transport_record()

    output = {
        "eval_type": "prompt-change",
        "adr": "ADR-057",
        "model": args.model,
        "identity": identity,
        "source": source,
        "runs_per_scenario": args.runs,
        "max_tokens": args.max_tokens,
        "security_critical": args.security_critical,
        "transport": transport,
        "comparison": {
            "before_score": comparison["before_score"],
            "after_score": comparison["after_score"],
            "delta": comparison["delta"],
            "scenario_count": comparison["scenario_count"],
            "scored_scenario_count": comparison["scored_scenario_count"],
            "api_calls": comparison["api_calls"],
            "est_tokens": comparison["est_tokens"],
        },
        "gate": gate,
        "detail": {"before": comparison["before_results"], "after": comparison["after_results"]},
    }

    json_output = json.dumps(output, indent=2)
    if args.output:
        Path(args.output).write_text(json_output, encoding="utf-8")
        print(f"\n  Results written to {args.output}", file=sys.stderr)
    else:
        print(json_output)

    print(f"  Transport: {transport_line(transport)}", file=sys.stderr)
    _print_gate_summary(gate)
    sys.exit(0 if gate["passed"] else 1)


# Gate keys that describe a scenario without failing it (issue #5601). Excluded
# base scenarios still count toward the stable-baseline floor, which can fail the
# gate as inconclusive.
_INFORMATIONAL_SIGNALS = (
    ("base_unstable_scenarios", "Base unstable (excluded from regressions and scores)"),
    (
        "base_unstable_security_scenarios",
        "Base unstable, security tier (excluded from regressions)",
    ),
    ("reason_mismatch_scenarios", "Reason wording differs (informational, non-gating)"),
)


def _print_informational_signals(gate: dict[str, Any]) -> None:
    """Print the non-gating scenario lists to stderr."""
    for key, label in _INFORMATIONAL_SIGNALS:
        if gate.get(key):
            print(f"  {label}: {gate[key]}", file=sys.stderr)


# Gate keys printed as `label: value` when truthy, in output order.
_GATE_LINES_BEFORE_SIGNALS = (
    ("improvements", "Improvements"),
    ("regressions", "Regressions"),
    ("flaky_scenarios", "Flaky"),
)
_GATE_LINES_AFTER_SIGNALS = (
    ("excluded_count", "Excluded base-unstable scenarios"),
    ("inconclusive_reason", "INCONCLUSIVE"),
    ("not_scored_scenarios", "Not scored (excluded runs)"),
    ("high_flakiness_scenarios", "BLOCKED (>40% flaky)"),
)


def _print_gate_lines(gate: dict[str, Any], lines: tuple[tuple[str, str], ...]) -> None:
    """Print each truthy gate key as `label: value` to stderr."""
    for key, label in lines:
        if gate.get(key):
            print(f"  {label}: {gate[key]}", file=sys.stderr)


def _print_gate_summary(gate: dict[str, Any]) -> None:
    """Print acceptance gate summary to stderr."""
    print(f"\n{'=' * 60}", file=sys.stderr)
    print(f"  ACCEPTANCE GATE: {gate['verdict']}", file=sys.stderr)
    print(f"{'=' * 60}", file=sys.stderr)
    print(
        f"  Before: {gate['before_score']:.0%}  After: {gate['after_score']:.0%}  "
        f"Delta: {gate['delta']:+.0%}",
        file=sys.stderr,
    )
    print("  Criteria:", file=sys.stderr)
    for criterion, passed in gate["criteria"].items():
        if criterion in NON_GATING_CRITERIA:
            value = "yes" if passed else "no"
            print(f"    {criterion}: {value} (informational, non-gating)", file=sys.stderr)
        else:
            mark = "PASS" if passed else "FAIL"
            print(f"    {criterion}: {mark}", file=sys.stderr)

    _print_gate_lines(gate, _GATE_LINES_BEFORE_SIGNALS)
    _print_informational_signals(gate)
    _print_gate_lines(gate, _GATE_LINES_AFTER_SIGNALS)
    if gate.get("insufficient_scored_scenarios"):
        print(
            f"  BLOCKED (< {gate['required_scored_runs']} scored runs, after): "
            f"{gate['insufficient_scored_scenarios']}",
            file=sys.stderr,
        )
    if gate.get("insufficient_scored_before"):
        print(
            f"  Insufficient scored runs (before, informational): "
            f"{gate['insufficient_scored_before']}",
            file=sys.stderr,
        )
    print(f"{'=' * 60}", file=sys.stderr)


def _is_provider_outage(exc: Exception) -> bool:
    """True when the eval could not RUN because the model provider was
    unavailable, as opposed to the variant having regressed. A regression is a
    pass/fail verdict (exit 1), never an exception, so any error reaching the
    top-level handler is an execution fault. This narrows that to infrastructure
    outages (quota exhaustion, rate limiting, transient 5xx, timeout, network)
    using the normalized message shapes call_api / _providers emit. The caller
    exits 3 (ADR-035 external) with a provider-unavailable message, so the gate
    never reports success without running and the caller decides whether to
    skip. Set a reachable EVAL_PROVIDER to keep the gate live during an outage
    of the default transport.
    """
    msg = str(exc).lower()
    outage_markers = (
        "usage limit",  # budget/quota exhausted (HTTP 400 usage limits)
        "rate limit",
        "too many requests",  # 429
        "timed out",
        "network error",
        "returned http 408",
        "returned http 429",
        "returned http 500",
        "returned http 502",
        "returned http 503",
        "returned http 504",
    )
    return any(marker in msg for marker in outage_markers)


def _run_or_exit(
    api_key: str,
    before_text: str,
    after_text: str,
    scenarios: list[dict[str, Any]],
    args: argparse.Namespace,
    source: str,
    pinned: PinnedInputs | None = None,
) -> None:
    try:
        _run_and_report(api_key, before_text, after_text, scenarios, args, source, pinned)
    except RuntimeError as error:
        # Name the transport on a failed run too: a hub rejection and a direct
        # API failure read alike otherwise.
        print(f"  Transport: {transport_line(transport_record())}", file=sys.stderr)
        if isinstance(error, MalformedProviderMetadataError):
            raise
        if _eval_common.is_billing_error_message(str(error)):
            print(
                "ERROR: eval blocked, the provider account has no credit. "
                "Set EVAL_PROVIDER=claude-subscription and run again; "
                f"the request is not at fault: {error}",
                file=sys.stderr,
            )
            sys.exit(EXIT_BILLING)
        if _is_provider_outage(error):
            print(
                f"ERROR: provider unavailable, behavioral eval could not run: {error}",
                file=sys.stderr,
            )
            sys.exit(EXIT_EXTERNAL)
        print(f"ERROR: eval failed: {error}", file=sys.stderr)
        sys.exit(EXIT_EXTERNAL)


def main() -> None:
    args = _parse_args()
    try:
        apply_selection(
            provider=getattr(args, "provider", None),
            harness=getattr(args, "harness", None),
            billing=getattr(args, "billing", None),
        )
    except BillingMatrixError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)

    try:
        scenarios_data = read_scenarios_file(args.scenarios)
        scenarios = parse_scenarios(scenarios_data, args.scenarios)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    # Before any base blob is read: the identity records this commit, and the
    # before text is read from it, not from a ref name that can move.
    pinned = pin_inputs(args, scenarios_data)

    print(f"  Scenarios: {len(scenarios)} loaded from {args.scenarios}", file=sys.stderr)
    print(f"  Runs per scenario: {args.runs}", file=sys.stderr)
    print(f"  Security-critical: {args.security_critical}", file=sys.stderr)
    print(f"  Model: {args.model}", file=sys.stderr)

    try:
        before_text, after_text, source = _load_prompts(args, pinned.base_commit)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    print(f"  Source: {source}", file=sys.stderr)
    print(f"  Before: {len(before_text)} chars, After: {len(after_text)} chars", file=sys.stderr)

    if before_text == after_text:
        print("  WARNING: before and after prompt text are identical", file=sys.stderr)

    # Last input check, shared with --dry-run: every model call would be lost
    # if the results file could not be written at the end of the run.
    try:
        prepare_output_path(args.output)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    if args.dry_run:
        print("\n  DRY RUN: inputs validated, no API calls made", file=sys.stderr)
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "scenarios": len(scenarios),
                    "before_chars": len(before_text),
                    "after_chars": len(after_text),
                    "runs": args.runs,
                    "max_tokens": args.max_tokens,
                    "security_critical": args.security_critical,
                    "est_api_calls": len(scenarios) * 2 * args.runs,
                    "max_resample_api_calls": len(scenarios) * args.base_resamples,
                },
                indent=2,
            )
        )
        sys.exit(0)

    # A non-default provider self-loads its own credential (see the adapter's
    # transport factory), so do not require ANTHROPIC_API_KEY in that case.
    provider = os.environ.get("EVAL_PROVIDER", "").strip()
    try:
        api_key = load_api_key_for_selected_provider(provider)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    try:
        verify_model_available(api_key, args.model)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    _run_or_exit(api_key, before_text, after_text, scenarios, args, source, pinned)


if __name__ == "__main__":  # pragma: no cover
    main()
