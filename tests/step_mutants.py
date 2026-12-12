"""Rebuild one function or class of a module with one piece of source changed.

A negative control runs a check against a copy of the code it guards and expects the check to
fail. A step bound uses a slower copy that keeps the output and changes only the cost. A stale
cache check uses a copy that changes one placement and so changes the answer.
"""

from __future__ import annotations

import builtins
import types
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType


def mutant_of(module: ModuleType, name: str, old: str, new: str) -> types.FunctionType | type:
    """Run ``module``'s source with ``old`` replaced by ``new`` and return its ``name``.

    The source is compiled under the real file name, so a step meter rooted at the module's
    folder counts the copy as the same code.

    Returns:
        The function or class ``name`` as the changed source defines it.
    """
    source = Path(str(module.__file__)).read_text(encoding="utf-8")
    if source.count(old) != 1:
        pytest.fail(f"{name}: {old!r} is not in the source exactly once, point this at it again")
    scope = {
        "__name__": module.__name__,
        "__file__": module.__file__,
        "__builtins__": builtins,
    }
    code = compile(source.replace(old, new), str(module.__file__), "exec", dont_inherit=True)
    types.FunctionType(code, scope)()
    rebuilt = scope[name]
    if not isinstance(rebuilt, types.FunctionType | type):
        pytest.fail(f"{name} is not a function or a class in the rebuilt source")
    return rebuilt


def function_mutant_of(module: ModuleType, name: str, old: str, new: str) -> types.FunctionType:
    """Rebuild the function ``name`` of ``module`` with ``old`` replaced by ``new``.

    Returns:
        The function as the changed source defines it. A class or any other name fails the test.
    """
    rebuilt = mutant_of(module, name, old, new)
    if not isinstance(rebuilt, types.FunctionType):
        pytest.fail(f"{name} is not a function in the rebuilt source")
    return rebuilt
