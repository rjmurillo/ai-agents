"""Hub queries for model picks, and the metrics read from their saved answers.

The hub password stays outside this repository, so this module follows
``router_hub.py``: it prints bounded gateway calls and reads the saved results.
"""

from __future__ import annotations

from math import inf
from typing import TYPE_CHECKING, TypedDict, cast

from scripts.forge.schema import ForgeError, Metrics, Subject

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from scripts.forge.schema import Window
    from scripts.friction_judge.schema import JsonValue

POPULATION = "every hub request of the pick that names a session, all clients and projects"

# ``half`` 0 is the whole window. Halves 1 and 2 split the sessions of one pick by
# start time. A successful request that reported no output counts against
# completeness and stays out of the percentiles. Fresh tokens leave out cache reads,
# as in the transcripts, and ``fresh`` is their sum over one session.
QUERY = """
WITH picked AS (
    SELECT concat(model, '@', effort) AS pick, session_id, ts, is_error, output_tokens,
           input_tokens + output_tokens + cache_write_tokens AS fresh_tokens
    FROM hub.requests_meta
    WHERE session_id != '' AND concat(model, '@', effort) IN {picks:Array(String)}
      AND ts >= {start:DateTime64(6, 'UTC')} AND ts < {end:DateTime64(6, 'UTC')}
), ranked AS (
    SELECT pick, session_id, fresh,
           row_number() OVER (PARTITION BY pick ORDER BY first_ts, session_id) AS rank,
           count() OVER (PARTITION BY pick) AS total
    FROM (
        SELECT pick, session_id, min(ts) AS first_ts, sum(fresh_tokens) AS fresh
        FROM picked GROUP BY pick, session_id
    )
), labeled AS (
    SELECT pick, session_id, fresh, arrayJoin([0, if(rank <= intDiv(total, 2), 1, 2)]) AS half
    FROM ranked
)
SELECT l.pick AS pick, l.half AS half, uniqExact(p.session_id) AS sessions,
       count() AS requests, countIf(p.is_error = 1) AS errors,
       countIf(p.is_error = 0 AND p.output_tokens > 0) AS measured,
       quantileExactIf(0.5)(p.output_tokens, p.is_error = 0 AND p.output_tokens > 0) AS output_p50,
       quantileExactIf(0.9)(p.output_tokens, p.is_error = 0 AND p.output_tokens > 0) AS output_p90,
       arrayReduce('quantileExact(0.5)', groupUniqArray((p.session_id, l.fresh)).2) AS fresh_p50
FROM picked AS p INNER JOIN labeled AS l ON p.session_id = l.session_id AND p.pick = l.pick
GROUP BY pick, half ORDER BY pick, half
"""
COLUMNS = (
    "pick",
    "half",
    "sessions",
    "requests",
    "errors",
    "measured",
    "output_p50",
    "output_p90",
    "fresh_p50",
)


class HubProfileCall(TypedDict):
    """One gateway call: the query and its bound parameters."""

    query: str
    params: dict[str, str | list[str]]


class HubHalves(TypedDict):
    """The metrics of a pick: the whole window, then its two halves."""

    whole: Metrics
    first: Metrics
    second: Metrics


# One entry per pick of the call. None is a pick the hub had no request of. A missing
# key is a subject the call did not ask about.
HubAnswers = dict[str, HubHalves | None]


class HubAnswer(TypedDict):
    """The gateway's answer: column names, then one list per row."""

    columns: list[str]
    rows: list[list[str | float]]


class HubResults(TypedDict):
    """A saved answer with the call that produced it."""

    params: dict[str, str | list[str]]
    result: HubAnswer


def hub_call(picks: Iterable[Subject], window: Window) -> HubProfileCall:
    """One bounded query for every model pick.

    Returns:
        The call.
    """
    return HubProfileCall(
        query=QUERY,
        params={
            "picks": [pick.slug for pick in picks],
            "start": f"{window.start} 00:00:00",
            "end": f"{window.end} 00:00:00",
        },
    )


def _metrics(row: Mapping[str, float]) -> Metrics:
    requests, errors = int(row["requests"]), int(row["errors"])
    accepted, measured = requests - errors, row["measured"]
    return Metrics(
        sessions=int(row["sessions"]),
        requests=requests,
        completeness=round(measured / accepted, 4) if accepted else None,
        output_tokens_p50=row["output_p50"] if measured else None,
        output_tokens_p90=row["output_p90"] if measured else None,
        fresh_tokens_per_session_p50=row["fresh_p50"] if measured else None,
        request_error_rate=round(errors / requests, 4) if requests else None,
        tool_calls=None,
        tool_error_rate=None,
        tool_share=None,
        failure_modes=None,
        models=None,
        pr_session_rate=None,
    )


_NO_SESSIONS = dict(zip(COLUMNS[2:], [0.0] * 7, strict=True))
_COUNTS = ("sessions", "requests", "errors", "measured")


def _halves(pick: str, rows: dict[float, dict[str, float]]) -> HubHalves:
    if set(rows) == {0, 2} and rows[0]["sessions"] == 1:
        # The first half of one session is empty.
        rows = {**rows, 1: _NO_SESSIONS}
    if set(rows) != {0, 1, 2}:
        message = f"hub answer for {pick} has halves {sorted(rows)}, expected 0, 1, 2"
        raise ForgeError(message)
    if wrong := [name for name in _COUNTS if rows[0][name] != rows[1][name] + rows[2][name]]:
        message = f"hub answer for {pick}: the halves do not add up to the whole in {wrong}"
        raise ForgeError(message)
    whole, first, second = (_metrics(rows[half]) for half in (0, 1, 2))
    return HubHalves(whole=whole, first=first, second=second)


def _count(value: str | float) -> float:
    number = float(value)
    if not 0 <= number < inf:
        message = f"{number} is not a count"
        raise ValueError(message)
    return number


def _values(numbers: Iterable[str | float]) -> dict[str, float]:
    values = dict(zip(COLUMNS[2:], map(_count, numbers), strict=True))
    if values["errors"] + values["measured"] > values["requests"]:
        message = "the errors and the measured requests exceed the requests"
        raise ValueError(message)
    return values


def parse_results(data: JsonValue, picks: Sequence[Subject], window: Window) -> HubAnswers:
    """Read ``{"params": ..., "result": {"columns": [...], "rows": [[...]]}}``.

    ``params`` must be the parameters of the call for these picks and this
    window, so an answer for another week cannot be filed under this one.

    Returns:
        Slug to metrics for each pick of the call. A pick with no traffic has None.

    Raises:
        ForgeError: The answer is for another call, or is not the shape that
            ``QUERY`` returns.
    """
    if not isinstance(data, dict) or not isinstance(data.get("result"), dict):
        message = "hub results need a params object and a result object"
        raise ForgeError(message)
    results = cast("HubResults", data)
    if results.get("params") != hub_call(picks, window)["params"]:
        message = "hub results are for other picks or another window: run hub-call again"
        raise ForgeError(message)
    columns, rows = results["result"].get("columns"), results["result"].get("rows")
    if not isinstance(rows, list) or (rows and columns != list(COLUMNS)):
        message = f"hub answer columns are {columns}, expected {list(COLUMNS)}"
        raise ForgeError(message)
    by_pick: dict[str, dict[float, dict[str, float]]] = {pick.slug: {} for pick in picks}
    for row in rows:
        try:
            pick, half, values = str(row[0]), _count(row[1]), _values(row[2:])
        except (LookupError, TypeError, ValueError, OverflowError) as exc:
            message = f"hub answer row is malformed: {exc!r}"
            raise ForgeError(message) from exc
        if pick not in by_pick or half in by_pick[pick]:
            message = f"hub answer row is for another pick or repeated: {pick} {half}"
            raise ForgeError(message)
        by_pick[pick][half] = values
    return {pick: _halves(pick, halves) if halves else None for pick, halves in by_pick.items()}
