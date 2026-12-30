"""Grade the behavior in run records with the Forge's fidelity test.

``grade`` asks whether the work was right. This asks whether the copy behaved like
the recorded sessions of the same model pick. Each record counts as one session, by
the definitions that the Forge uses for a transcript, and the limits are the Forge's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, TypedDict

from scripts.cradle.sandbox import CradleError
from scripts.forge.labels import failure_mode, model_label, tool_name
from scripts.forge.measure import add_request, compare, halves, holds, measure, new_tally
from scripts.forge.schema import Subject

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.cradle.record import Record
    from scripts.forge.measure import SessionTally
    from scripts.forge.schema import Check
    from scripts.forge.store import Forge

SAME = "same behavior"
DIFFERENT = "different behavior"
TOO_FEW = "too few runs"
NOT_GRADEABLE = "not gradeable"
NOT_GRADED = "not graded"

HTTP_OK = 200
#: The one store whose sessions hold what a record holds: Claude Code's own.
COMPARABLE_SOURCE = "transcripts"
#: The API allows no longer tool name. A forged one can be of any length.
TOOL_NAME_CHARS = 128
FRESH_FIELDS = ("input_tokens", "output_tokens", "cache_write_tokens")


class Pick(NamedTuple):
    """What must be equal in all records of one verdict."""

    subject: Subject
    arm: str
    settings: tuple[tuple[str, str], ...]


class Verdict(TypedDict):
    """The Forge's comparison, with the runs behind it."""

    verdict: str
    subject: str
    runs: list[str]
    #: The other runs, each with the reason.
    not_counted: dict[str, str]
    baseline: str
    digest: str
    checks: list[Check]
    #: The earlier half of the runs against the later half.
    stability: list[Check]


def _asked(record: Record) -> list[Record]:
    """The Forge counts a harness that the worker started as a session of its own.

    Returns:
        The model calls of the worker's own session. An older record names no other.
    """
    return [row for row in record["requests"] if not row.get("nested")]


def _answered(record: Record) -> list[Record]:
    return [row for row in _asked(record) if row["http_status"] == HTTP_OK]


def _why_not(record: Record) -> str | None:
    """The Forge gives each tool call to the model that made it. An older record does not
    name that model, so such a run cannot be counted when two models answered.

    Returns:
        Why a run is no session of its model pick, or None when it is one.
    """
    if record["status"] == "infrastructure_error":
        return "infrastructure error"
    models = {row["model"] for row in _answered(record)}
    if not models:
        return "no model answered"
    if record["subject"]["model"] not in models:
        return "only a second model answered"
    # The names of the calls come from the worker's stream, and the requests from the gateway.
    # A name that the gateway never saw would take its calls out of the count.
    callers = {action.get("model") for action in record["actions"]}
    if callers - {None} - {row["model"] for row in _asked(record)}:
        return "a tool call names a model that no request has"
    unclear = len(models) > 1 and None in callers
    return "a second model answered, and a tool call does not name its model" if unclear else None


def _has_answer(action: Record) -> bool:
    """A call that got no result leaves no trace, and each real result leaves one.

    Returns:
        Whether the call got a result.
    """
    return bool(action["output"] or action["exit_code"] is not None or action["is_error"])


def _workflow_calls(record: Record) -> list[Record]:
    """The Forge also reads the transcript of each agent of a workflow.

    Only the stream proves that a workflow ran. A call that it lacks for another reason,
    such as an answer to a request for a summary, is in no transcript.

    Returns:
        The calls that the agents of a workflow can have made. An older record names none.
    """
    ran = any(action["tool"] == "Workflow" for action in record["actions"])
    return record["unseen_calls"] if ran and "unseen_calls" in record else []


def tally_of(record: Record) -> SessionTally:
    """Count a record the way the Forge counts the transcript of a session.

    Returns:
        The tally of the replies and the tool calls of the subject's model.
    """
    subject = record["subject"]["model"]
    label = model_label(subject)
    tally = new_tally(record["run_id"], record["started_at"])
    for row in _answered(record):
        if row["model"] != subject:
            continue
        tally["records"] += 1
        tally["models"][label] += 1
        # A reply that broke off has no count. It is incomplete, and not a reply of 0 tokens.
        if row["output_tokens"] is not None:
            tally["complete"] += 1
            fresh = sum(row[field] or 0 for field in FRESH_FIELDS)
            add_request(tally, str(row["index"]), row["output_tokens"], fresh)
    for action in record["actions"]:
        if (action.get("model") or subject) != subject:
            continue
        tally["tools"][tool_name(action["tool"][:TOOL_NAME_CHARS])] += 1
        tally["tool_results"] += _has_answer(action)
        if action["is_error"]:
            tally["failure_modes"][failure_mode(action["output"])] += 1
    for call in _workflow_calls(record):
        if call["model"] == subject:
            tally["tools"][tool_name(call["tool"][:TOOL_NAME_CHARS])] += 1
    return tally


def refuse_repeats(records: Sequence[Record]) -> None:
    """
    Raises:
        CradleError: A run is in the list twice.
    """
    if len({record["run_id"] for record in records}) != len(records):
        message = "a run is in the list twice"
        raise CradleError(message)


def _pick(records: Sequence[Record]) -> Pick:
    picks = {
        Pick(
            Subject.parse("model", record["subject"]["model"], record["subject"]["effort"]),
            record["experiment"]["arm"],
            tuple(sorted(record["subject"]["settings"].items())),
        )
        for record in records
    }
    if len(picks) != 1:
        message = "one verdict needs records of one model, effort, arm, and settings"
        raise CradleError(message)
    refuse_repeats(records)
    return picks.pop()


def _word(checks: Sequence[Check], stability: Sequence[Check], *, whole: bool) -> str:
    """Ask what the Forge asks of a stored candidate: it must agree with itself first.

    The limits are for groups of sessions, so a thin group proves neither answer. When
    a run does not count, the rest is a selection. A worker can take its own run out:
    it can stop its harness so that the run looks broken.

    Returns:
        The verdict on a group of runs.
    """
    if any(c["name"] == "sessions" and c["status"] != "pass" for c in (*checks, *stability)):
        return TOO_FEW
    if not whole or not holds(stability):
        return NOT_GRADEABLE
    return SAME if holds(checks) else DIFFERENT


def fidelity(records: Sequence[Record], store: Forge) -> Verdict:
    """Compare a group of runs with the baseline of their model pick.

    The baseline is the one of the day of the first counted run, so later behavior of
    the model never leaks in.

    Returns:
        The verdict, with each check, and the runs that are no session of the pick.

    Raises:
        CradleError: The records do not belong together, or the pick's baseline
            comes from a store that a record cannot be compared with.
    """
    pick = _pick(records)
    reasons = {record["run_id"]: _why_not(record) for record in records}
    counted = [record for record in records if reasons[record["run_id"]] is None]
    day = min(record["started_at"] for record in counted or records)[:10]
    baseline = store.baseline(pick.subject, day)
    if baseline["graded_source"] != COMPARABLE_SOURCE:
        message = f"the baseline of {pick.subject.slug} is from the {baseline['graded_source']}"
        raise CradleError(message)
    tallies = [tally_of(record) for record in counted]
    checks = compare(baseline["metrics"], measure(tallies))
    first, second = halves(tallies)
    stability = compare(measure(first), measure(second))
    whole = len(counted) == len(records)
    return Verdict(
        verdict=_word(checks, stability, whole=whole) if tallies else NOT_GRADED,
        subject=pick.subject.slug,
        runs=[record["run_id"] for record in counted],
        not_counted={run: reason for run, reason in reasons.items() if reason},
        baseline=baseline["version"],
        digest=baseline["digest"],
        checks=checks,
        stability=stability,
    )
