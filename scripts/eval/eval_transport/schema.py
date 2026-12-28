"""The shape of the `transport` block that `_transport_record` builds."""

from __future__ import annotations

from typing import NotRequired, TypedDict

__all__ = ["TransportRecord"]


class TransportRecord(TypedDict):
    """The `transport` block of a result file. Names and hosts, never a token."""

    provider: str | None
    harness: str | None
    payer: str | None
    credential_steps: list[str]
    endpoint_host: str | None
    inherited_settings: list[str] | None
    #: Rows a `--resume` read back. This transport did not produce them.
    resumed_records: NotRequired[int]
