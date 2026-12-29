"""The `transport` block of a harness run, which `EVAL_PROVIDER` does not select."""

from __future__ import annotations

from typing import TYPE_CHECKING

from eval_transport import record as transports

from .run import PROVIDER

if TYPE_CHECKING:
    from eval_transport.schema import TransportRecord

__all__ = ["row_transport", "run_transport"]


def row_transport() -> TransportRecord:
    """Build the block for one result row.

    Returns:
        The transport of a harness call.
    """
    return transports.transport_record(provider=PROVIDER)


def run_transport(calls: int | None = None) -> TransportRecord | None:
    """Build the block for the whole run and print it on stderr.

    Returns:
        The block, or None when `calls` is zero.
    """
    return transports.reported_transport(provider=PROVIDER, calls=calls)
