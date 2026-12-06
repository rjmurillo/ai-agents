"""Tests for tests.step_mutants: it changes one expression and refuses a vague match."""

from __future__ import annotations

from types import ModuleType
from typing import TYPE_CHECKING

import pytest

from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from pathlib import Path

_SOURCE = """\
def label(value):
    return "old " + value


class Box:
    kind = "old"
"""


def _load(tmp_path: Path) -> ModuleType:
    """Import a small module whose source file lives under ``tmp_path``.

    Returns:
        The imported module.
    """
    module = ModuleType("mutant_subject")
    path = tmp_path / "mutant_subject.py"
    path.write_text(_SOURCE, encoding="utf-8")
    module.__file__ = str(path)
    return module


def test_it_returns_the_function_as_the_changed_source_defines_it(tmp_path: Path) -> None:
    module = _load(tmp_path)

    rebuilt = mutant_of(module, "label", '"old "', '"new "')

    if rebuilt("x") != "new x":
        pytest.fail(f"expected the changed expression to run, got {rebuilt('x')!r}")


def test_it_returns_a_class_too(tmp_path: Path) -> None:
    module = _load(tmp_path)

    rebuilt = mutant_of(module, "Box", 'kind = "old"', 'kind = "new"')

    if not isinstance(rebuilt, type) or getattr(rebuilt, "kind", None) != "new":
        pytest.fail(f"expected the changed class, got {rebuilt!r}")


@pytest.mark.parametrize("old", ["not in the source", '"old'], ids=["absent", "twice"])
def test_it_refuses_an_expression_that_is_not_in_the_source_exactly_once(
    tmp_path: Path, old: str
) -> None:
    module = _load(tmp_path)

    with pytest.raises(pytest.fail.Exception, match="exactly once"):
        mutant_of(module, "label", old, "x")


def test_it_refuses_a_name_that_is_not_a_function_or_a_class(tmp_path: Path) -> None:
    module = _load(tmp_path)

    with pytest.raises(pytest.fail.Exception, match="not a function or a class"):
        mutant_of(module, "__name__", "def label", "def label")
