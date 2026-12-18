"""Gated and judged acceptance of one run, and the cost tokens of one run.

ADR-132 rule 2: a run is accepted in the gated reading when every deterministic
check passes and the run is not void, did not time out, and has no isolation
hit. No rubric item is promoted, so the judge adds no term. The judged reading
also needs every rubric item to pass. The stored field `accepted` is the judged
reading and keeps that meaning.

ADR-132 rule 4.2: the cost of a run is the provider count when the row holds an
integer there. The run under test can write the files that `tokens` comes from,
and it cannot write the provider log. A Codex row takes `tokens` from the rollout files in
`codex-home`, which the run writes. A Codex row with no provider count has no cost: the gated
reading never prices it from those files, and the report counts and names it
(`run_writable_cost`). A Claude row takes `tokens` from the event stream that the harness
captured, so `tokens` stays its cost when the provider count is missing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .wv_types import Doc

GATED, JUDGED = "gated", "judged"
# Harnesses whose `tokens` come from files that the run can write (the rollout files).
RUN_WRITABLE_TOKEN_HARNESSES = frozenset({"codex"})
ACCEPTANCES = (GATED, JUDGED)


def check_acceptance(acceptance: str) -> str:
    """Refuse a name that is not an acceptance reading.

    Returns:
        The same name.

    Raises:
        ValueError: When `acceptance` is not `gated` or `judged`.
    """
    if acceptance not in ACCEPTANCES:
        msg = f"acceptance must be one of {ACCEPTANCES}, got {acceptance!r}"
        raise ValueError(msg)
    return acceptance


def gated_of(row: Doc) -> bool:
    """Tell whether a row is accepted in the gated reading.

    A stored boolean `gated` stands. A row without one (the rows of runs 1 and
    2) is derived from `checks`, `void`, `timed_out`, and `isolation_hit`. An
    empty or missing `checks` map is not accepted.

    Returns:
        True when every check passed and the run is clean.
    """
    stored = row.get("gated")
    if isinstance(stored, (bool,)):
        return stored
    checks = row.get("checks") or {}
    clean = not row.get("void") and not row.get("timed_out") and not row.get("isolation_hit")
    return bool(checks) and all(bool(ok) for ok in checks.values()) and clean


def accepted_under(row: Doc, acceptance: str) -> bool:
    """Tell whether a row is accepted in the named reading.

    Returns:
        The gated reading for `gated`. For `judged`, the stored `accepted` field.
    """
    if check_acceptance(acceptance) == GATED:
        return gated_of(row)
    return bool(row.get("accepted"))


def _provider_count(row: Doc) -> int | None:
    """Return the provider count of a row.

    Returns:
        The count when it is an integer that is not a boolean, else None.
    """
    count = row.get("provider_tokens")
    return count if isinstance(count, int) and not isinstance(count, (bool,)) else None


def run_writable_cost(row: Doc) -> bool:
    """Tell whether the only count of a row is one that the run could write.

    Returns:
        True when the row has no provider count and its harness reads `tokens` from files of
        the run (`RUN_WRITABLE_TOKEN_HARNESSES`).
    """
    return _provider_count(row) is None and row.get("harness") in RUN_WRITABLE_TOKEN_HARNESSES


def cost_tokens(row: Doc) -> int | None:
    """Return the tokens that price a run.

    Returns:
        `provider_tokens` when it is an integer. Else None for a row whose `tokens` come from
        run-writable files (`run_writable_cost`). Else `tokens` (None without usage).
    """
    count = _provider_count(row)
    if count is not None:
        return count
    if run_writable_cost(row):
        return None
    tokens = row.get("tokens")
    return int(tokens) if tokens is not None else None


def token_differences(rows: list[Doc]) -> tuple[int, int]:
    """Count the rows where the two token figures disagree, and the rows with no provider count.

    A row differs when it has a provider count and `tokens` is missing or unequal.

    Returns:
        The pair (rows that differ, rows with no provider count).
    """
    counts = [(_provider_count(r), r.get("tokens")) for r in rows]
    differ = sum(1 for provider, tokens in counts if provider is not None and provider != tokens)
    return differ, sum(1 for provider, _ in counts if provider is None)
