"""Scope and session work grows about linearly, measured in steps and not in seconds.

The step meter counts bytecode inside the skill's scripts, so a loaded runner cannot change
a result. Work inside one C call, such as a system call or a scan of a list, is one
instruction: a slowdown hidden there is not seen. Each bound has a control that fails it.
The synthetic repositories and the workload come from ``test_scope_scaling``.

``RepositoryScope.add`` and ``reject`` are linear in the roots they hold. ``matches`` is
linear in the checkouts for one session and linear in the sessions for one checkout count, so
a whole run costs sessions times checkouts. That product is the shape of the work: the
matching tests the session cwd against each root. The bounds below guard each axis alone.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

import pytest
import repository_scope
from repository_scope import (
    RepositoryScope,
    ScopeRoot,
    count_sessions_by_root,
    resolve_repository_scope,
)
from session_discovery import clear_cwd_resolution_cache
from test_scope_scaling import build_world, make_sessions, match_and_count, ref_scope

from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

_SCRIPTS = Path(repository_scope.__file__).parent
# Twice the checkouts is twice the steps as shipped, and four times when every selected
# checkout expands its common directory again. Measured on 8 and 16 checkouts: 2.00 times as
# shipped, 3.98 times for ``ref_scope``. Linear code measures 2.00 and n log n about 2.25.
_CHECKOUT_GROWTH = 2.2
# Twice the sessions is twice the steps. Measured on 12 and 24 sessions: 1.77 times as
# shipped, 3.46 times when every session counts all the sessions again. The sizes are small
# because the meter is slow: the quadratic control runs about 257,000 counted steps here.
_SESSION_GROWTH = 2.2
_SESSION_COUNTS = (12, 24)
# ``add`` and ``reject`` on synthetic roots that need no Git: twice the roots, twice the steps.
# Measured on 250 and 500 roots: 2.00 times as shipped, 3.81 to 3.94 times for each mutant.
_BUILD_GROWTH = 2.2
_ROOT_COUNTS = (250, 500)
# ``matches`` on one scope: twice the checkouts for one workload, or twice the sessions for one
# checkout count. Measured: 1.86 times for 12 and 24 checkouts, 2.00 times for 24 and 48
# sessions as shipped; 3.70 and 2.42 times for the two mutants.
_MATCH_GROWTH = 2.2
_MATCH_CHECKOUTS = (12, 24)
_MATCH_SESSIONS = (24, 48)
# Both counts divide by the checkouts and by three, so every checkout gets the same share of
# sessions at each size and a session costs the same at every size.
_SESSIONS_FOR_CHECKOUTS = 48
_CHECKOUTS_FOR_SESSIONS = 12


def _steps(run: Callable[[], object]) -> int:
    """Bytecode instructions the skill's scripts execute during ``run()``."""
    count = steps_in(run, _SCRIPTS)
    assert count > 0, "the meter counted nothing inside the skill's scripts"
    return count


def _assert_growth(small: int, large: int, bound: float, message: str) -> None:
    """Fail when ``large`` steps exceed ``bound`` times ``small`` steps."""
    assert large <= bound * small, (
        f"{message}: {small} steps, then {large} steps, over the {bound} times bound"
    )


@pytest.fixture
def worlds(tmp_path) -> Iterator[dict[int, dict[str, Any]]]:
    """One synthetic repository of 8 checkouts and one of 16.

    Built per test and not per module: a wider fixture would run git before the suite's
    per-test guards clear an inherited ``GIT_DIR``.
    """
    worlds = {}
    for checkouts in (8, 16):
        root = tmp_path / f"world-{checkouts}"
        root.mkdir()
        worlds[checkouts] = build_world(root, checkouts - 1)
    yield worlds
    clear_cwd_resolution_cache()  # leave no resolved cwd behind for a later test


def _assert_scope_steps_stay_near_double(worlds, resolve) -> None:
    small, large = (
        _steps(partial(resolve, [world["main"], *world["trees"]]))
        for world in (worlds[8], worlds[16])
    )
    _assert_growth(
        small,
        large,
        _CHECKOUT_GROWTH,
        f"scope work grows too fast with checkouts for {resolve.__name__} (8 checkouts, then 16)",
    )


def _assert_session_steps_double(worlds, work) -> None:
    world = worlds[16]
    counts = []
    for session_count in _SESSION_COUNTS:
        clear_cwd_resolution_cache()  # each count starts cold, as a run does
        scope = resolve_repository_scope([world["main"], *world["trees"]])
        sessions = make_sessions(world, session_count)
        counts.append(_steps(partial(work, scope, sessions)))
    small, large = counts
    few, many = _SESSION_COUNTS
    _assert_growth(
        small,
        large,
        _SESSION_GROWTH,
        f"session work is not linear for {work.__name__} ({few} sessions, then {many})",
    )


def test_scope_steps_stay_near_double_when_the_checkouts_double(worlds):
    _assert_scope_steps_stay_near_double(worlds, resolve_repository_scope)


def test_the_checkout_bound_fails_when_every_checkout_expands_again(worlds):
    """Negative control: the same check, on logic that expands for every selected checkout."""
    # "DID NOT RAISE" below means the meter no longer sees the expansion: the check is blind.
    with pytest.raises(AssertionError, match="scope work grows too fast"):
        _assert_scope_steps_stay_near_double(worlds, ref_scope)


def test_matching_and_counting_steps_double_when_the_sessions_double(worlds):
    _assert_session_steps_double(worlds, match_and_count)


def recount_per_session(scope: RepositoryScope, sessions: list[dict[str, Any]]) -> None:
    """A controlled mutant of ``match_and_count``: every session counts all of them again."""
    for session in sessions:
        scope.matches("copilot", session["meta"])
        count_sessions_by_root(sessions, scope.paths)


def test_the_session_bound_fails_when_every_session_recounts(worlds):
    """Negative control: the same check, on a workload that is quadratic in sessions."""
    with pytest.raises(AssertionError, match="session work is not linear"):
        _assert_session_steps_double(worlds, recount_per_session)


# Synthetic scopes: paths that need not exist, so the counts hold only the scope's own work.

_OUTSIDE_ONE_IN = 3
_Sessions = Sequence[Mapping[str, Mapping[str, object]]]


@pytest.fixture(autouse=True)
def _fresh_cwd_cache() -> Iterator[None]:
    clear_cwd_resolution_cache()
    yield
    clear_cwd_resolution_cache()  # leave no resolved cwd behind for a later test


def _add_checkouts(scope: RepositoryScope, base: Path, count: int) -> None:
    roots = (
        ScopeRoot(base / f"checkout-{index}", "worktree", "synthetic") for index in range(count)
    )
    deque(map(scope.add, roots), maxlen=0)


def _fill(scope_class: type[RepositoryScope], base: Path, count: int) -> RepositoryScope:
    """Reject ``count`` roots, then add ``count`` others, the way a scan meets both.

    Returns:
        The scope that holds both sets of roots.
    """
    scope = scope_class()
    for index in range(count):
        scope.reject(base / f"gone-{index}", "synthetic")
    _add_checkouts(scope, base, count)
    return scope


def _matching_sessions(base: Path, checkouts: int, count: int) -> _Sessions:
    """Sessions with a cwd of their own, spread over every checkout, one in three outside.

    Returns:
        ``count`` session records, each with a ``meta`` that holds a ``cwd`` and its history.
    """
    sessions = []
    for index in range(count):
        outside = index % _OUTSIDE_ONE_IN == _OUTSIDE_ONE_IN - 1
        home = "outside" if outside else f"checkout-{index % checkouts}"
        cwd = str(base / home / f"dir-{index}")
        sessions.append({"meta": {"cwd": cwd, "cwd_history": [cwd]}})
    return sessions


def _match_all(scope: RepositoryScope, sessions: _Sessions) -> None:
    for session in sessions:
        scope.matches("copilot", session["meta"])


def _assert_build_steps_double(scope_class: type[RepositoryScope], base: Path) -> None:
    small, large = (_steps(partial(_fill, scope_class, base, count)) for count in _ROOT_COUNTS)
    few, many = _ROOT_COUNTS
    _assert_growth(
        small, large, _BUILD_GROWTH, f"scope building is not linear for {few} and {many} roots"
    )


def _assert_match_steps_double(scope_class: type[RepositoryScope], base: Path, axis: str) -> None:
    """Check ``matches`` over all sessions when ``axis`` (checkouts or sessions) doubles."""
    if axis == "checkouts":
        sizes = [(count, _SESSIONS_FOR_CHECKOUTS) for count in _MATCH_CHECKOUTS]
    else:
        sizes = [(_CHECKOUTS_FOR_SESSIONS, count) for count in _MATCH_SESSIONS]
    counts = []
    for checkouts, session_count in sizes:
        clear_cwd_resolution_cache()  # each count starts cold, as a run does
        scope = scope_class()
        _add_checkouts(scope, base, checkouts)
        sessions = _matching_sessions(base, checkouts, session_count)
        counts.append(_steps(partial(_match_all, scope, sessions)))
    small, large = counts
    _assert_growth(
        small, large, _MATCH_GROWTH, f"matching is not linear in the {axis}, which doubled"
    )


def test_adding_and_rejecting_roots_take_steps_in_proportion_to_the_roots(tmp_path):
    _assert_build_steps_double(RepositoryScope, tmp_path)


# Each mutant puts back one pre-change shape of ``RepositoryScope`` and keeps its output. A
# bare ``in`` on a list is one C call the meter cannot see, so these put back the comprehension
# and the generator that the shipped code used before the sets.
_INCLUDED_LIST = "[item.path for item in self.included]"
_BUILD_MUTANTS = {
    "add_rebuilds_the_path_list": (
        "if root.path not in self._included_paths:",
        f"if root.path not in {_INCLUDED_LIST}:",
    ),
    "add_rebuilds_the_rejected_list": (
        "if root.path in self._rejected_paths:",
        "if True:",
    ),
    "reject_scans_both_lists": (
        "if path not in self._included_paths and path not in self._rejected_paths:",
        f"if path not in {_INCLUDED_LIST} and all(item.path != path for item in self.rejected):",
    ),
}


@pytest.mark.parametrize("name", sorted(_BUILD_MUTANTS))
def test_the_build_bound_fails_when_the_quadratic_shape_comes_back(name, tmp_path):
    """Negative control: the same check, on the class with one old cost put back."""
    old, new = _BUILD_MUTANTS[name]
    mutant = mutant_of(repository_scope, "RepositoryScope", old, new)
    # "DID NOT RAISE" below means the meter no longer sees the old cost: the check is blind.
    with pytest.raises(AssertionError, match="scope building is not linear"):
        _assert_build_steps_double(mutant, tmp_path)


def test_the_mutants_build_the_same_scope_as_the_shipped_class(tmp_path):
    """The controls change the cost and not the answer, or they would prove nothing."""
    shipped = _fill(RepositoryScope, tmp_path, 12)
    expected = (shipped.paths, [item.path for item in shipped.rejected])
    for old, new in _BUILD_MUTANTS.values():
        rebuilt = _fill(mutant_of(repository_scope, "RepositoryScope", old, new), tmp_path, 12)
        assert (rebuilt.paths, [item.path for item in rebuilt.rejected]) == expected


def test_matching_steps_double_when_the_checkouts_double(tmp_path):
    _assert_match_steps_double(RepositoryScope, tmp_path, "checkouts")


def test_matching_steps_double_when_the_sessions_double(tmp_path):
    _assert_match_steps_double(RepositoryScope, tmp_path, "sessions")


def test_the_checkout_match_bound_fails_when_each_session_tests_every_checkout_per_checkout(
    tmp_path,
):
    """Negative control: matching that repeats its whole scan once per checkout."""
    mutant = mutant_of(
        repository_scope,
        "RepositoryScope",
        "admitted = copilot_session_matches_repos(meta, self.paths)",
        "admitted = sum(\n"
        "    1 for _ in self.paths if copilot_session_matches_repos(meta, self.paths)\n"
        ") > 0",
    )
    with pytest.raises(AssertionError, match="matching is not linear in the checkouts"):
        _assert_match_steps_double(mutant, tmp_path, "checkouts")


def test_the_session_match_bound_fails_when_each_session_reads_every_earlier_one(tmp_path):
    """Negative control: each miss walks the fence cache once per checkout, so it grows."""
    mutant = mutant_of(
        repository_scope,
        "RepositoryScope",
        "self._fenced[key] = self._deepest_is_rejected(cwd)",
        "self._fenced[key] = self._deepest_is_rejected(cwd) "
        "if sum(1 for _ in self._fenced for _ in self._path_list) >= 0 else False",
    )
    with pytest.raises(AssertionError, match="matching is not linear in the sessions"):
        _assert_match_steps_double(mutant, tmp_path, "sessions")
