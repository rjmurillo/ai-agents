"""Cost bound for the alias guard in build/scripts/validate_agent_matrix_refs.py.

A frontmatter block whose merge keys chain through aliases cost 21.67 seconds before the guard
(see ``TestAliasAmplification`` in ``test_validate_agent_matrix_refs.py``). This file bounds that
cost in steps, not seconds, so a loaded runner cannot fail it.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from tests.growth_meter import assert_growth
from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_validator() -> ModuleType:
    path = REPO_ROOT / "build" / "scripts" / "validate_agent_matrix_refs.py"
    spec = importlib.util.spec_from_file_location("validate_agent_matrix_refs", path)
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


vamr = _load_validator()

# The chain is measured where the alias work would run: the validator and PyYAML.
_ROOTS = (Path(str(vamr.__file__)).parent, Path(str(yaml.__file__)).parent)
# Measured 2026-12-25 on PyYAML 6.0.5, on a chain with no description key: 23,129 steps at
# depths 3, 4, 8 and 15 as shipped. With the alias refusal removed: 99,116 at depth 3 and
# 440,452 at depth 15 (4.44 times). The bound sits between 1.0 and 4.44.
# PyYAML 6.0.4 and later keep one entry for each repeated merge key, so the unguarded cost
# grows with the length of the text, not with 9 ** depth. Far apart depths show that growth.
# An older PyYAML expands 9 ** 15 entries, so the negative control would not finish on it.
_CHAIN_DEPTHS = (3, 15)
_CHAIN_GROWTH = 1.5
_ALIAS_REFUSAL = "if self.check_event(yaml.events.AliasEvent):"
_NO_REFUSAL = "if False:"


def _chain(levels: int) -> str:
    """Build frontmatter whose merge chain names ``9 ** levels`` entries through aliases.

    It has no ``description`` key, so a loader that expands the chain still reports no agent,
    the same answer as the shipped loader gives. Only the cost differs.

    Returns:
        The text of a markdown file with that frontmatter.
    """
    rows = ["a: &a {x: x}"]
    previous = "a"
    for name in "bcdefghijklmnop"[:levels]:
        fanout = ", ".join(f"*{previous}" for _ in range(9))
        rows.append(f"{name}: &{name} {{<<: [{fanout}]}}")
        previous = name
    return "---\n" + "\n".join(rows) + "\n---\n\n# Doc\n"


def _chain_folder(base: Path, levels: int) -> Path:
    folder = base / f"depth{levels}"
    folder.mkdir(parents=True)
    (folder / "bomb.md").write_text(_chain(levels), encoding="utf-8")
    return folder


def _chain_steps(known_agents: Callable[[Path, str], set[str]], base: Path, levels: int) -> int:
    folder = _chain_folder(base, levels)
    return steps_in(lambda: known_agents(folder, ".md"), *_ROOTS)


def _assert_flat_chain_steps(known_agents: Callable[[Path, str], set[str]], base: Path) -> None:
    small, large = (_chain_steps(known_agents, base, depth) for depth in _CHAIN_DEPTHS)
    assert_growth(small, large, _CHAIN_GROWTH, f"steps at depth {_CHAIN_DEPTHS}")


def test_a_merge_key_chain_costs_the_same_at_every_depth(tmp_path: Path) -> None:
    _assert_flat_chain_steps(vamr.known_agents, tmp_path)


def test_the_chain_bound_fails_when_the_loader_expands_aliases(tmp_path: Path) -> None:
    """Negative control: the same check on the module with the alias refusal removed.

    The mutant gives the same answer as the shipped function, so the check only sees its cost.
    """
    expanding = mutant_of(vamr, "known_agents", _ALIAS_REFUSAL, _NO_REFUSAL)
    folder = _chain_folder(tmp_path / "same_answer", _CHAIN_DEPTHS[0])
    if expanding(folder, ".md") != vamr.known_agents(folder, ".md"):
        pytest.fail("the mutant changes the answer, so it is not a cost only control")

    with pytest.raises(AssertionError, match="steps at depth"):
        _assert_flat_chain_steps(expanding, tmp_path / "measured")
