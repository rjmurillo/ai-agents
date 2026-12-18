"""Join the attempts of a run folder to a provider-log export and void the foreign ones."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from .wv_records import load_records, write_json

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_types import Doc, Json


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
    unconfirmed = record.get("harness") == "codex" and not served.models
    causes = [
        (set(seen) - {record["requested_model"]}, f"foreign model: {seen}"),
        (
            facts.get("error") and served.errors > 0,
            f"provider error: {served.errors} failed requests",
        ),
        (
            unconfirmed and not record.get("timed_out"),
            "served model not confirmed by the provider log",
        ),
    ]
    return next((reason for hit, reason in causes if hit), None)


def confirm_models(runs: Path, served: Doc) -> list[str]:
    """Join attempts to the provider log by session id. Return the run ids that became void.

    An attempt is void when the stream or the log shows a model other than the
    requested one (compared as sets), or when it ended in an error and the log
    shows failed requests for the session. A Codex attempt is also void when the
    log has no row for it: the Codex stream names no model, so the log is its
    only proof. A timed out Codex attempt with no row stays as it is, because
    it is already not accepted. The log's token total, failed request count,
    and efforts are stored as `provider_tokens`, `provider_errors`, and
    `provider_efforts`. A record with no `facts` (a setup failure) is left alone.

    Returns:
        The run ids that became void in this call.
    """
    changed = []
    for folder, record in load_records(runs):
        if record.get("void") or "facts" not in record:
            continue
        entry = served_of(served.get(record["facts"].get("session") or ""))
        record["provider_tokens"] = entry.tokens
        record["provider_errors"] = entry.errors
        record["provider_efforts"] = entry.efforts
        if record.get("harness") == "codex":
            record["facts"]["served_models"] = entry.models
        reason = _void_reason(record, entry)
        if reason:
            record["void"] = reason
            changed.append(record["run_id"])
        write_json(folder / "record.json", record)
    return changed
