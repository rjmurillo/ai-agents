"""The one failure type of a harness run, named after the provider."""

from __future__ import annotations

from _claude_cli import PROVIDER_LABEL

__all__ = ["PROVIDER_LABEL", "harness_error"]


def harness_error(detail: str) -> RuntimeError:
    """Build the error that makes the runner record the cell as errored.

    Returns:
        The error, for the caller to raise.
    """
    return RuntimeError(f"{PROVIDER_LABEL} {detail}")
