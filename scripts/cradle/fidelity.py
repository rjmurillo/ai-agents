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
MAIN = "main"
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
    not_counted: list[str]
    #: Tool calls of subagents that no one can match to a model.
    calls_left_out: int
    baseline: str
    digest: str
    checks: list[Check]
    #: The earlier half of the runs against the later half.
    stability: list[Check]


def _has_answer(action: Record) -> bool:
    """A run can end while a call is open. The record then has no text and no exit code.

    Returns:
        Whether the call got a result.
    """
    return bool(action["output"]) or action["exit_code"] is not None or action["is_error"]


def tally_of(record: Record) -> SessionTally:
    """Count a record the way the Forge counts the transcript of a session.

    The Forge gives each tool call to the model that made it. A record names the actor
    and not the model. So when a second model answered in the run, only the calls of the
    main agent count, because the subject's model made those.

    Returns:
        The tally of what the subject's model did.
    """
    model = record["subject"]["model"]
    answered = [row for row in record["requests"] if row["http_status"] == HTTP_OK]
    alone = all(row["model"] == model for row in answered)
    tally = new_tally(record["run_id"], record["started_at"])
    for row in answered:
        if row["model"] != model:
            continue
        tally["records"] += 1
        tally["complete"] += row["output_tokens"] is not None
        tally["models"][model_label(model)] += 1
        fresh = sum(row[field] or 0 for field in FRESH_FIELDS)
        add_request(tally, str(row["index"]), row["output_tokens"] or 0, fresh)
    for action in record["actions"]:
        if not alone and action["actor"] != MAIN:
            continue
        tally["tools"][tool_name(action["tool"][:TOOL_NAME_CHARS])] += 1
        tally["tool_results"] += _has_answer(action)
        if action["is_error"]:
            tally["failure_modes"][failure_mode(action["output"])] += 1
    return tally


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
    if len({record["run_id"] for record in records}) != len(records):
        message = "a run is in the list twice"
        raise CradleError(message)
    return picks.pop()


def _word(checks: Sequence[Check], stability: Sequence[Check]) -> str:
    """Ask what the Forge asks of a stored candidate: it must agree with itself first.

    The limits are for groups of sessions, so a thin group proves neither answer.

    Returns:
        The verdict on a group of runs.
    """
    if any(c["name"] == "sessions" and c["status"] != "pass" for c in (*checks, *stability)):
        return TOO_FEW
    if not holds(stability):
        return NOT_GRADEABLE
    return SAME if holds(checks) else DIFFERENT


def fidelity(records: Sequence[Record], store: Forge) -> Verdict:
    """Compare a group of runs with the baseline of their model pick.

    The baseline is the one of the day of the first run, so later behavior of the
    model never leaks in.

    Returns:
        The verdict, with each check. An infrastructure error is not a session.

    Raises:
        CradleError: The records do not belong together, or the pick's baseline
            comes from a store that a record cannot be compared with.
    """
    pick = _pick(records)
    baseline = store.baseline(pick.subject, min(record["started_at"] for record in records)[:10])
    if baseline["graded_source"] != COMPARABLE_SOURCE:
        message = f"the baseline of {pick.subject.slug} is from the {baseline['graded_source']}"
        raise CradleError(message)
    counted = [record for record in records if record["status"] != "infrastructure_error"]
    tallies = [tally_of(record) for record in counted]
    checks = compare(baseline["metrics"], measure(tallies))
    first, second = halves(tallies)
    stability = compare(measure(first), measure(second))
    return Verdict(
        verdict=_word(checks, stability) if tallies else NOT_GRADED,
        subject=pick.subject.slug,
        runs=[record["run_id"] for record in counted],
        not_counted=[r["run_id"] for r in records if r["status"] == "infrastructure_error"],
        calls_left_out=sum(len(record["actions"]) for record in counted)
        - sum(tally["tools"].total() for tally in tallies),
        baseline=baseline["version"],
        digest=baseline["digest"],
        checks=checks,
        stability=stability,
    )
