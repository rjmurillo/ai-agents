"""PlanRunner: cost + scope estimation. DESIGN-004 §5.3a.

Imports `MODEL_PRICING_RATES_USD_PER_1K_TOKENS` and `PRICING_RATE_AS_OF`
from `_eval_common.py`. T4-3's `_report_aggregator.py` imports the same
constants from the same owner.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, TypedDict, TypeVar, cast

from _billing_matrix import is_default_anthropic
from _eval_agent_types import ExecutionPlan, Fixture, VariantLiteral
from _eval_common import (
    EST_TOKENS_PER_CALL,
    MODEL_PRICING_RATES_USD_PER_1K_TOKENS,
    PRICING_RATE_AS_OF,
    cost_basis,
)
from _eval_errors import SpendCeilingReachedError, TemperatureDeprecatedError

if TYPE_CHECKING:
    from collections.abc import Callable

# Default variants for the v1 spike (ADR-058): one agent prompt vs. one
# baseline prompt. Held in a tuple to make the structure obvious at the call
# site. The form-factor v2 spike (Issue #1875) opts into the third `skill`
# variant via FORM_FACTOR_VARIANTS; the default stays two-wide so the v1
# cost plan and its locked dry-run output do not move.
VARIANTS: tuple[str, ...] = ("agent", "baseline")
# Issue #1875: the v2 form-factor spike compares all three variants so the
# report can compute the agent-baseline, skill-baseline, and agent-skill
# pairwise CIs. Opt in with `--include-skill` on the runner.
FORM_FACTOR_VARIANTS: tuple[str, ...] = ("agent", "baseline", "skill")
SUPPORTED_VARIANTS = frozenset(FORM_FACTOR_VARIANTS)

# Token estimation: 70/30 input/output split. Reflects observed v1/v2 spike
# traces (input ~ system prompt + user message; output ~ short verdict +
# brief explanation, capped at 80 words by OUTPUT_SHAPE_SUFFIX). Refined
# when the live run produces measured numbers; for the dry-run preview,
# this heuristic is fine.
_INPUT_TOKEN_FRACTION = 0.7
_OUTPUT_TOKEN_FRACTION = 1.0 - _INPUT_TOKEN_FRACTION


class UnsupportedModelError(Exception):
    """Raised when build_plan is called with an unpriced model id."""


def _estimate_tokens(planned_calls: int) -> tuple[int, int]:
    total_tokens = planned_calls * EST_TOKENS_PER_CALL
    tokens_in = int(total_tokens * _INPUT_TOKEN_FRACTION)
    tokens_out = total_tokens - tokens_in
    return tokens_in, tokens_out


def _estimate_cost_usd(model_id: str, tokens_in: int, tokens_out: int) -> float:
    rates = MODEL_PRICING_RATES_USD_PER_1K_TOKENS.get(model_id)
    if rates is None:
        raise UnsupportedModelError(
            f"No pricing rate for model_id={model_id!r}. "
            f"Add it to MODEL_PRICING_RATES_USD_PER_1K_TOKENS in _eval_common.py."
        )
    return float((tokens_in * rates["input"] + tokens_out * rates["output"]) / 1000.0)


class PlanRunner:
    """Compute the planned execution scope and cost estimate."""

    @staticmethod
    def build_plan(
        fixtures: list[Fixture],
        model_id: str,
        n_runs: int = 3,
        variants: tuple[str, ...] = VARIANTS,
        provider: str | None = None,
    ) -> ExecutionPlan:
        if not fixtures:
            raise ValueError("build_plan requires at least one fixture")
        if n_runs < 1:
            raise ValueError(f"n_runs must be >= 1, got {n_runs}")
        if not variants:
            raise ValueError("build_plan requires at least one variant")
        duplicate_variants = sorted(
            {variant for variant in variants if variants.count(variant) > 1}
        )
        if duplicate_variants:
            raise ValueError(f"duplicate variants are not allowed: {duplicate_variants}")
        unsupported_variants = sorted(set(variants) - SUPPORTED_VARIANTS)
        if unsupported_variants:
            raise ValueError(f"unsupported variant(s): {unsupported_variants}")
        validated_variants = tuple(cast(VariantLiteral, variant) for variant in variants)

        planned_calls = len(fixtures) * len(variants) * n_runs
        tokens_in, tokens_out = _estimate_tokens(planned_calls)
        basis = cost_basis(provider)
        cost_usd = (
            None if basis == "requests" else _estimate_cost_usd(model_id, tokens_in, tokens_out)
        )

        return ExecutionPlan(
            fixtures=fixtures,
            variants=validated_variants,
            n_runs=n_runs,
            model_id=model_id,
            planned_calls=planned_calls,
            estimated_tokens_in=tokens_in,
            estimated_tokens_out=tokens_out,
            estimated_cost_usd=cost_usd,
            pricing_rate_as_of=PRICING_RATE_AS_OF,
            cost_basis=basis,
        )

    @staticmethod
    def format_plan_lines(plan: ExecutionPlan) -> list[str]:
        """Lines printed by `--dry-run`. Format is locked by the test suite.

        The USD line is unchanged for every per-token provider. A quota-billed
        provider gets a different line rather than a zero-dollar one, because
        `cost_estimate_usd=0.00` would read as a free run.
        """
        if plan.estimated_cost_usd is None:
            cost_line = f"cost_estimate_requests={plan.planned_calls} basis=requests"
        else:
            cost_line = (
                f"cost_estimate_usd={plan.estimated_cost_usd:.2f} "
                f"rate_as_of={plan.pricing_rate_as_of}"
            )
        return [
            f"planned_calls={plan.planned_calls}",
            f"estimated_tokens_in={plan.estimated_tokens_in}",
            f"estimated_tokens_out={plan.estimated_tokens_out}",
            cost_line,
        ]


# https://platform.claude.com/docs/en/about-claude/models/overview
# Only models with verified context limits and flat first-party prices qualify.
_CONTEXT_LIMITS = {
    "claude-haiku-4-5": 200_000,
    "claude-opus-4-6": 1_000_000,
    "claude-opus-4-8": 1_000_000,
    "claude-opus-5": 1_000_000,
    "claude-opus-5-5": 1_000_000,
    "claude-sonnet-4-6": 1_000_000,
    "claude-sonnet-5": 1_000_000,
    "claude-sonnet-5-5": 1_000_000,
}
_US_INFERENCE_MULTIPLIER = Decimal("1.1")


def _billed(value: int | str | dict[str, int] | None) -> bool:
    """Tell whether a usage field records billed work.

    Returns:
        False when the field is absent or holds only zeros, as on a plain text call.
    """
    if value is None or value == 0:
        return False
    if isinstance(value, dict):
        return any(_billed(item) for item in value.values())
    return True


_T = TypeVar("_T")


class SpendCeilingReport(TypedDict):
    ceiling_usd: float
    accounted_usd: float
    next_request_reserve_usd: float
    planned_calls: int
    completed_calls: int
    incomplete: bool


def parse_ceiling(value: str) -> Decimal:
    error = "ceiling must be a finite dollar amount between 0.000000001 and 1e12"
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(error) from exc
    # Keep all comparisons exact with the default Decimal precision.
    if not amount.is_finite() or not Decimal("0.000000001") <= amount <= Decimal("1e12"):
        raise ValueError(error)
    return amount


class SpendCeiling:
    def __init__(
        self, ceiling_usd: Decimal, model_id: str, provider: str | None, max_tokens: int
    ) -> None:
        if not is_default_anthropic(provider) or model_id not in _CONTEXT_LIMITS:
            message = (
                "--ceiling-usd requires the first-party Anthropic API (anthropic or "
                "claude-api) and a model with a verified context limit and flat USD pricing"
            )
            raise ValueError(message)
        rates = MODEL_PRICING_RATES_USD_PER_1K_TOKENS[model_id]
        self.ceiling_usd = ceiling_usd
        self.accounted_usd = Decimal(0)
        self.input_limit = _CONTEXT_LIMITS[model_id]
        self.output_limit = max_tokens
        self.input_rate = Decimal(str(rates["input"])) / 1000
        self.output_rate = Decimal(str(rates["output"])) / 1000
        # https://platform.claude.com/docs/en/manage-claude/data-residency#pricing
        # Claude 4.6+ may inherit a US-only workspace setting. Preserve that
        # setting and reserve at its rate until the response identifies its geo.
        self.geo_multiplier = (
            Decimal(1) if model_id == "claude-haiku-4-5" else (_US_INFERENCE_MULTIPLIER)
        )
        self.reserve_usd = (
            self.input_limit * self.input_rate + max_tokens * self.output_rate
        ) * self.geo_multiplier
        self.incomplete = False
        self.temperature_rejected = False

    def require_capacity(self) -> None:
        if self.accounted_usd + self.reserve_usd > self.ceiling_usd:
            self.incomplete = True
            raise SpendCeilingReachedError

    def reserve(self) -> None:
        self.require_capacity()
        self.accounted_usd += self.reserve_usd

    def charge(self, send: Callable[[], _T]) -> _T:
        """Reserve one request's maximum cost, send it, and settle the result.

        Returns:
            The response that `send` returns.

        Raises:
            TemperatureDeprecatedError: The model rejects `temperature`. The
                reservation stays, and later requests in this invocation omit it.
        """
        self.reserve()
        try:
            result = send()
        except TemperatureDeprecatedError:
            self.temperature_rejected = True
            raise
        if isinstance(result, dict):
            self.settle(result.get("usage"))
        return result

    def settle(self, usage: dict[str, int | str | dict[str, int] | None] | None) -> None:
        """Release unused reservation only on a verifiable usage envelope."""
        if not isinstance(usage, dict):
            return
        match usage.get("input_tokens"), usage.get("output_tokens"):
            case (bool(), _) | (_, bool()):
                return
            case int(tokens_in), int(tokens_out):
                pass
            case _:
                return
        # This text-only request does not enable cache writes or server tools.
        # Keep the full reservation if the provider returns unexpected metadata.
        unexpected_usage = (
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
            "server_tool_use",
        )
        if (
            0 <= tokens_in <= self.input_limit
            and 0 <= tokens_out <= self.output_limit
            and not any(_billed(usage.get(field)) for field in unexpected_usage)
        ):
            multiplier = (
                Decimal(1) if usage.get("inference_geo") == "global" else self.geo_multiplier
            )
            actual = (tokens_in * self.input_rate + tokens_out * self.output_rate) * multiplier
            self.accounted_usd -= self.reserve_usd - actual

    def report(self, completed_calls: int, planned_calls: int) -> SpendCeilingReport:
        return SpendCeilingReport(
            ceiling_usd=float(self.ceiling_usd),
            accounted_usd=float(self.accounted_usd),
            next_request_reserve_usd=float(self.reserve_usd),
            completed_calls=completed_calls,
            planned_calls=planned_calls,
            incomplete=self.incomplete,
        )
