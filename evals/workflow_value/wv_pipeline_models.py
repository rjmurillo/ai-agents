"""Join the attempts of a run folder to a provider-log export and void the foreign ones."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from .wv_records import load_records, write_json

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_types import Doc, Json

UNCONFIRMED = "served model not confirmed by the provider log"


def needs_provider_confirmation(run: Doc, served: Json) -> bool:
    """Check the provider evidence of a Codex attempt.

    Returns:
        True when the attempt is eligible but lacks matching model evidence.
    """
    if run.get("harness") != "codex" or run.get("void") or run.get("timed_out"):
        return False
    return (
        not isinstance(served, list)
        or not served
        or any(model != run.get("requested_model") for model in served)
    )


class Served(NamedTuple):
    """What the provider log holds for one session. `tokens` is None when it has no total."""

    models: list[str]
    tokens: int | None
    errors: int
    efforts: list[str]


def _count(value: Json) -> int:
    return value if isinstance(value, int) else 0


def served_of(entry: Json) -> Served:
    """Read one export entry.

    The entry is a list of model ids, or an object
    `{"models": [...], "tokens": N, "errors": N, "efforts": [...]}`. The last
    three keys are optional. `errors` counts the failed requests of the session.

    Returns:
        The model ids, the token total, the failed request count, and the efforts.
    """
    doc = entry if isinstance(entry, dict) else {"models": entry}
    models = doc.get("models")
    tokens = doc.get("tokens")
    return Served(
        list(models) if isinstance(models, list) else [],
        tokens if isinstance(tokens, int) else None,
        _count(doc.get("errors")),
        list(doc.get("efforts") or []),
    )


def _void_reason(record: Doc, served: Served) -> str | None:
    """Return the R-VOID cause (4, 5, or 6) that the provider log shows, or None.

    Returns:
        The void reason text, or None when the attempt stands.
    """
    facts = record["facts"]
    seen = list(dict.fromkeys([*(facts.get("served_models") or []), *served.models]))
    unconfirmed = record.get("harness") == "codex" and not seen
    causes = [
        (set(seen) - {record["requested_model"]}, f"foreign model: {seen}"),
        (
            facts.get("error") and served.errors > 0,
            f"provider error: {served.errors} failed requests",
        ),
        (
            unconfirmed and not record.get("timed_out"),
            UNCONFIRMED,
        ),
    ]
    return next((reason for hit, reason in causes if hit), None)


def confirm_models(runs: Path, served: Doc, *, finalize_missing: bool = False) -> list[str]:
    """Join attempts to the provider log by session id. Return the run ids that became void.

    An attempt is void when the stream or the log shows a model other than the
    requested one (compared as sets), or when it ended in an error and the log
    shows failed requests for the session. A Codex attempt is also void when the
    log has no row for it and the operator explicitly finalizes the export. A late
    row otherwise leaves the attempt waiting for confirmation and does not use a retry.
    A timed out Codex attempt with no row stays as it is, because
    it is already not accepted. The log's token total, failed request count,
    and efforts are stored as `provider_tokens`, `provider_errors`, and
    `provider_efforts`. A record with no `facts` (a setup failure) is left alone.
    An attempt voided solely for missing evidence can be reconsidered when that evidence arrives.

    Returns:
        The run ids that became void in this call.
    """
    changed = []
    for folder, record in load_records(runs):
        previous = record.get("void")
        if "facts" not in record:
            continue
        terminal = previous and previous != UNCONFIRMED
        entry = served_of(served.get(record["facts"].get("session") or ""))
        if entry.tokens is None and (terminal or (previous and not entry.models)):
            continue
        if entry.tokens is not None or "provider_tokens" not in record:
            record["provider_tokens"] = entry.tokens
        record["provider_errors"] = entry.errors
        record["provider_efforts"] = entry.efforts
        reason = previous if terminal else _void_reason(record, entry)
        if reason == UNCONFIRMED and not finalize_missing:
            continue
        if not terminal and entry.models and record.get("harness") == "codex":
            record["facts"]["served_models"] = entry.models
        record["void"] = reason
        if reason and reason != previous:
            changed.append(record["run_id"])
        write_json(folder / "record.json", record)
    return changed
