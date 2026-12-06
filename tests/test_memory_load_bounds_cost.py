"""Memory bound on the title path of load_memory (issue #7493, ADR-109 2026-11-20).

A title that is an alias of aliases must never be turned into text, so peak memory stays flat
as the alias depth grows. A bound on peak memory, not on seconds, so a loaded runner cannot fail it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from memory_enhancement import serena_integration as si
from tests.growth_meter import assert_growth, peak_bytes
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from memory_enhancement.serena_integration import MemoryWithCitations

# Peak memory at depth 3, then 4: about 132,800 then 132,900 bytes as shipped (1.00 times), and
# about 132,800 then 654,954 (4.93 times) with the title stringified (2026-12-06; the exact bytes
# move by a few hundred with the length of the temp path). The same mutant peaked at
# 6,530,232 bytes at depth 5 and 65,280,507 bytes at depth 6, and took 5.965 s of CPU there.
# The bound sits between 1.00 and 4.93.
_BOMB_DEPTHS = (3, 4)
_BOMB_GROWTH = 1.5
_BODY = "Move every service behind the gateway.\n"


def _write(tmp_path: Path, text: str, name: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _bomb_document(depth: int) -> str:
    # A title that is an alias of ``depth + 1`` levels of ten aliases each: 10**(depth + 1) leaves.
    levels = ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    for level in range(1, depth + 1):
        refs = ", ".join([f"*a{level - 1}"] * 10)
        levels.append(f"a{level}: &a{level} [{refs}]")
    return "---\n" + "\n".join(levels) + f"\ntitle: *a{depth}\n---\n\n" + _BODY


def _title_peak_bytes(
    load: Callable[[Path, Path], MemoryWithCitations | None], tmp_path: Path, depth: int
) -> int:
    path = _write(tmp_path, _bomb_document(depth), f"bomb{depth}.md")

    def run() -> None:
        load(path, tmp_path)

    return peak_bytes(run)


def _assert_flat_title_memory(
    load: Callable[[Path, Path], MemoryWithCitations | None], tmp_path: Path
) -> None:
    small, large = (_title_peak_bytes(load, tmp_path, depth) for depth in _BOMB_DEPTHS)
    assert_growth(small, large, _BOMB_GROWTH, f"peak memory in bytes at depth {_BOMB_DEPTHS}")


def test_an_alias_heavy_title_is_never_stringified(tmp_path: Path) -> None:
    """Nine levels of ten aliases each is 10**9 leaves if anything expands it with str()."""
    _assert_flat_title_memory(si.load_memory, tmp_path)  # on depths 3 and 4, before depth 8 runs

    memory = si.load_memory(_write(tmp_path, _bomb_document(8), "bomb.md"), tmp_path)

    assert memory is not None
    assert memory.title == "bomb"


def test_the_title_memory_bound_fails_when_the_title_is_stringified(tmp_path: Path) -> None:
    """Negative control: the same check on the shipped module with ``str()`` on the title.

    The mutant also returns another title, so the check runs on the two small documents only,
    where the mutant's cost is bounded.
    """
    stringified = mutant_of(
        si,
        "load_memory",
        "title = raw_title[:MAX_TITLE_CHARS] if isinstance(raw_title, str) else None",
        "title = str(raw_title)[:MAX_TITLE_CHARS] if raw_title is not None else None",
    )

    with pytest.raises(AssertionError, match="peak memory"):
        _assert_flat_title_memory(stringified, tmp_path)
