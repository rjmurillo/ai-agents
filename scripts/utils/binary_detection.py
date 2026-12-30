"""Shared content-based binary file detection for validation scripts."""

from __future__ import annotations

from pathlib import Path

BINARY_SAMPLE_BYTES = 8192


def is_binary_file(path: Path, sample_size: int = BINARY_SAMPLE_BYTES) -> bool:
    """Return True when the first ``sample_size`` bytes of ``path`` contain a NUL byte."""
    with path.open("rb") as handle:
        return b"\x00" in handle.read(sample_size)
