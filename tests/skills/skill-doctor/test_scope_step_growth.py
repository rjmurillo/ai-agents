"""Scope and session work grows about linearly, measured in steps and not in seconds.

The step meter counts bytecode inside the skill's scripts, so a loaded runner cannot change
a result. Work inside one C call, such as a system call or a scan of a list, is one
instruction: a slowdown hidden there is not seen. Each bound has a control that fails it.
The synthetic repositories and the workload come from ``test_scope_scaling``.

Building a scope with ``RepositoryScope.add`` and ``reject`` is linear in the roots added: each
call is one set lookup, apart from one scan of ``rejected`` when ``add`` takes a path that was
rejected before. The build bound uses roots that never overlap. The re-add bound fixes the
number of re-added paths and doubles the rejected roots, so each re-add is linear in them;
re-adding all of them is quadratic, and that product is the shape of the work. ``matches`` is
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
    RejectedRoot,
    RepositoryScope,
    ScopeRoot,
    count_sessions_by_root,
    resolve_repository_scope,
)
from session_discovery import clear_cwd_resolution_cache
from session_test_helpers import assert_equal
from test_scope_scaling import build_world, make_sessions, match_and_count, ref_scope

from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

_SCRIPTS = Path(repository_scope.__file__).parent
# Twice the checkouts is twice the steps as shipped, and four times when every selected
# checkout expands its common directory again. Measured on 8 and 16 checkouts: 2.00 times as
# shipped, 3.99 times for ``ref_scope``. The bound sits 10 percent over linear growth (2.00).
_CHECKOUT_GROWTH = 2.2
# Twice the sessions is twice the steps. Measured on 12 and 24 sessions: 1.77 times as
# shipped, 3.46 times when every session counts all the sessions again. The sizes are small
# because the meter is slow: the quadratic control runs about 257,000 counted steps here.
_SESSION_GROWTH = 2.2
_SESSION_COUNTS = (12, 24)
# ``add`` and ``reject`` on synthetic roots that need no Git: twice the roots, twice the steps.
# Measured on 250 and 500 roots: 2.00 times as shipped, 3.80 to 3.94 times for each mutant.
_BUILD_GROWTH = 2.2
_ROOT_COUNTS = (250, 500)
# Re-adding a fixed number of rejected paths: ``add`` scans ``rejected`` once for each, so the
# work is that count times the rejected roots. This guards the rejected-roots axis alone, the
# way the match bounds below guard one axis each. Re-adding all of them is quadratic by design.
# Measured on 100 and 200 rejected roots with 10 re-adds: 1.99 times as shipped, 4.11 times for
# the mutant. Re-adding all 100 and then all 200 takes 3.79 times as many steps.
_READD_COUNT = 10
_REJECTED_COUNTS = (100, 200)
_READD_GROWTH = 2.2
# ``matches`` on one scope: twice the checkouts for one workload, or twice the sessions for one
# checkout count. Measured: 1.86 times for 12 and 24 checkouts, 2.00 times for 24 and 48
# sessions as shipped; 3.70 and 2.41 times for the two mutants.
_MATCH_GROWTH = 2.2
_MATCH_CHECKOUTS = (12, 24)
_MATCH_SESSIONS = (24, 48)
# Both counts divide by the checkouts and by three. One session in three is outside, and the
# rest go to two in three of the checkouts, the same share at each size, so a session costs the
# same at every size.
_SESSIONS_FOR_CHECKOUTS = 48
_CHECKOUTS_FOR_SESSIONS = 12


@pytest.fixture(autouse=True)
def _fresh_cwd_cache() -> Iterator[None]:
    clear_cwd_resolution_cache()
    yield
    clear_cwd_resolution_cache()  # leave no resolved cwd behind for a later test


def _steps(run: Callable[[], object]) -> int:
    """Bytecode instructions the skill's scripts execute during ``run()``."""
    return steps_in(run, _SCRIPTS)


def _assert_growth(steps: Sequence[int], bound: float, message: str) -> None:
    """Fail when the second step count exceeds ``bound`` times the first."""
    small, large = steps
    # A count of zero means the meter saw none of the skill's scripts, so no bound is checked.
    assert 0 < large <= bound * small, (
        f"{message}: {small} steps, then {large} steps, over the {bound} times bound"
    )


@pytest.fixture
def worlds(tmp_path) -> dict[int, dict[str, Any]]:
    """One synthetic repository of 8 checkouts and one of 16.

    Built per test and not per module: a wider fixture would run git before the suite's
    per-test guards clear an inherited ``GIT_DIR``.

    Returns:
        The two worlds, keyed by their checkout count.
    """
    worlds = {}
    for checkouts in (8, 16):
        root = tmp_path / f"world-{checkouts}"
        root.mkdir()
        worlds[checkouts] = build_world(root, checkouts - 1)
    return worlds


def _assert_scope_steps_stay_near_double(worlds, resolve) -> None:
    steps = tuple(
        _steps(partial(resolve, [world["main"], *world["trees"]]))
        for world in (worlds[8], worlds[16])
    )
    _assert_growth(
        steps,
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
    few, many = _SESSION_COUNTS
    _assert_growth(
        (counts[0], counts[1]),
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


def _scope_of(
    scope_class: Callable[[], RepositoryScope], base: Path, checkouts: int, rejected: int = 0
) -> RepositoryScope:
    # Rejects first, then adds, the way a scan meets both.
    scope = scope_class()
    for index in range(rejected):
        scope.reject(base / f"gone-{index}", "synthetic")
    roots = (ScopeRoot(base / f"checkout-{n}", "worktree", "synthetic") for n in range(checkouts))
    deque(map(scope.add, roots), maxlen=0)
    return scope


def _matching_sessions(base: Path, checkouts: int, count: int) -> _Sessions:
    # Each session has its own cwd: one in three outside, the rest in two in three checkouts.
    sessions = []
    for index in range(count):
        outside = index % _OUTSIDE_ONE_IN == _OUTSIDE_ONE_IN - 1
        home = "outside" if outside else f"checkout-{index % checkouts}"
        cwd = str(base / home / f"dir-{index}")
        sessions.append({"meta": {"cwd": cwd, "cwd_history": [cwd]}})
    return sessions


def _match_all(scope: RepositoryScope, sessions: _Sessions) -> None:
    deque((scope.matches("copilot", item["meta"]) for item in sessions), maxlen=0)


def _cold_match_steps(
    scope_class: Callable[[], RepositoryScope], base: Path, size: tuple[int, int]
) -> int:
    # Steps to match ``size`` (checkouts, sessions) from a cold cwd cache, as a run does.
    checkouts, session_count = size
    clear_cwd_resolution_cache()
    scope = _scope_of(scope_class, base, checkouts)
    return _steps(partial(_match_all, scope, _matching_sessions(base, checkouts, session_count)))


def _assert_build_steps_double(scope_class: Callable[[], RepositoryScope], base: Path) -> None:
    steps = tuple(_steps(partial(_scope_of, scope_class, base, n, n)) for n in _ROOT_COUNTS)
    few, many = _ROOT_COUNTS
    _assert_growth(steps, _BUILD_GROWTH, f"scope building is not linear for {few} and {many} roots")


def _assert_match_steps_double(
    scope_class: Callable[[], RepositoryScope], base: Path, axis: str
) -> None:
    """Check ``matches`` over all sessions when ``axis`` (checkouts or sessions) doubles."""
    if axis == "checkouts":
        sizes = [(count, _SESSIONS_FOR_CHECKOUTS) for count in _MATCH_CHECKOUTS]
    else:
        sizes = [(_CHECKOUTS_FOR_SESSIONS, count) for count in _MATCH_SESSIONS]
    steps = tuple(_cold_match_steps(scope_class, base, size) for size in sizes)
    _assert_growth(steps, _MATCH_GROWTH, f"matching is not linear in the {axis}, which doubled")


def _mutant(old: str, new: str) -> Callable[[], RepositoryScope]:
    return mutant_of(repository_scope, "RepositoryScope", old, new)


def _rejected_scope(
    scope_class: Callable[[], RepositoryScope], base: Path, count: int
) -> RepositoryScope:
    scope = scope_class()
    deque((scope.reject(base / f"gone-{n}", "synthetic") for n in range(count)), maxlen=0)
    return scope


def _readd_roots(base: Path) -> list[ScopeRoot]:
    return [ScopeRoot(base / f"gone-{n}", "worktree", "synthetic") for n in range(_READD_COUNT)]


def _add_all(scope: RepositoryScope, roots: Sequence[ScopeRoot]) -> None:
    deque(map(scope.add, roots), maxlen=0)


def _assert_readd_steps_double(scope_class: Callable[[], RepositoryScope], base: Path) -> None:
    """Check that re-adding a fixed number of rejected paths grows with the rejected roots.

    The build runs before the meter starts, so only the re-adds are counted.
    """
    steps = []
    for count in _REJECTED_COUNTS:
        scope = _rejected_scope(scope_class, base, count)
        steps.append(_steps(partial(_add_all, scope, _readd_roots(base))))
    few, many = _REJECTED_COUNTS
    _assert_growth(
        tuple(steps), _READD_GROWTH, f"re-adding rejected paths is not linear in {few} and {many}"
    )


def test_re_adding_rejected_paths_takes_steps_in_proportion_to_the_rejected_roots(tmp_path):
    _assert_readd_steps_double(RepositoryScope, tmp_path)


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
    # "DID NOT RAISE" below means the meter no longer sees the old cost: the check is blind.
    with pytest.raises(AssertionError, match="scope building is not linear"):
        _assert_build_steps_double(_mutant(*_BUILD_MUTANTS[name]), tmp_path)


def test_the_mutants_build_the_same_scope_as_the_shipped_class(tmp_path):
    """The controls change the cost and not the answer, or they would prove nothing."""
    shipped = _scope_of(RepositoryScope, tmp_path, 12, 12)
    expected = (shipped.paths, [item.path for item in shipped.rejected])
    for old, new in _BUILD_MUTANTS.values():
        rebuilt = _scope_of(_mutant(old, new), tmp_path, 12, 12)
        assert (rebuilt.paths, [item.path for item in rebuilt.rejected]) == expected


# The re-add mutant keeps the filter and its result, and walks ``rejected`` again for each item
# it tests, so one re-add costs the square of the rejected roots.
_REJECTED_FILTER = "self.rejected = [item for item in self.rejected if item.path != root.path]"
_READD_MUTANT = (
    _REJECTED_FILTER,
    _REJECTED_FILTER.replace("root.path]", "root.path and sum(1 for _ in self.rejected) >= 0]"),
)


def test_the_re_add_bound_fails_when_each_re_add_walks_the_rejected_list_per_item(tmp_path):
    """Negative control: the same check, on a re-add that is quadratic in the rejected roots."""
    # "DID NOT RAISE" below means the meter no longer sees the old cost: the check is blind.
    with pytest.raises(AssertionError, match="re-adding rejected paths is not linear"):
        _assert_readd_steps_double(_mutant(*_READD_MUTANT), tmp_path)


def test_the_re_add_mutant_leaves_the_same_lists_as_the_shipped_class(tmp_path):
    """The control changes the cost and not the answer, or it would prove nothing."""
    results = []
    for scope_class in (RepositoryScope, _mutant(*_READD_MUTANT)):
        scope = _rejected_scope(scope_class, tmp_path, 30)
        _add_all(scope, _readd_roots(tmp_path))
        results.append((scope.paths, [item.path for item in scope.rejected]))
    # Both lists keep their order: ``paths`` follows the order of the re-adds.
    kept = (
        [root.path for root in _readd_roots(tmp_path)],
        [tmp_path / f"gone-{n}" for n in range(_READD_COUNT, 30)],
    )
    assert_equal(results, [kept, kept], "the re-add mutant changed the lists")


def test_matching_steps_double_when_the_checkouts_double(tmp_path):
    _assert_match_steps_double(RepositoryScope, tmp_path, "checkouts")


def test_matching_steps_double_when_the_sessions_double(tmp_path):
    _assert_match_steps_double(RepositoryScope, tmp_path, "sessions")


_EVERY_PATH_PER_CHECKOUT = (
    "admitted = sum(\n"
    "    1 for _ in self.paths if copilot_session_matches_repos(meta, self.paths)\n"
    ") > 0"
)
_WALK_FENCE_PER_CHECKOUT = (
    "self._fenced[key] = self._deepest_is_rejected(cwd) "
    "if sum(1 for _ in self._fenced for _ in self.included) >= 0 else False"
)
_MATCH_MUTANTS = {
    "checkouts": (
        "admitted = copilot_session_matches_repos(meta, self.paths)",
        _EVERY_PATH_PER_CHECKOUT,
    ),
    "sessions": ("self._fenced[key] = self._deepest_is_rejected(cwd)", _WALK_FENCE_PER_CHECKOUT),
}


def _fenced_session(base: Path) -> dict[str, dict[str, str | list[str]]]:
    # A session inside the rejected ``checkout-1/inner``, held by the included ``checkout-1``.
    cwd = str(base / "checkout-1" / "inner" / "deep")
    return {"meta": {"cwd": cwd, "cwd_history": [cwd]}}


def _equivalence_sessions(base: Path) -> _Sessions:
    # Twelve sessions over six checkouts, then the one the rejected ``checkout-1/inner`` fences.
    return [*_matching_sessions(base, 6, 12), _fenced_session(base)]


# Session 1 sits in ``checkout-1`` outside ``inner``, so the fence must keep it in scope.
_SIBLING_OF_FENCED = 1


def _answers(scope_class: Callable[[], RepositoryScope], base: Path) -> list[bool]:
    scope = _scope_of(scope_class, base, 6, 2)
    scope.reject(base / "checkout-1" / "inner", "synthetic")
    return [scope.matches("copilot", {**item["meta"]}) for item in _equivalence_sessions(base)]


def test_the_match_mutants_give_the_same_answers_as_the_shipped_class(tmp_path):
    """The match controls change the cost and not the answer, or they would prove nothing."""
    expected = _answers(RepositoryScope, tmp_path)
    answers = [_answers(_mutant(*pair), tmp_path) for pair in _MATCH_MUTANTS.values()]
    assert_equal(sorted(set(expected)), [False, True], "the workload lacks an in or out session")
    for axis, found in zip(_MATCH_MUTANTS, answers, strict=True):
        assert_equal(found, expected, f"the {axis} mutant changed the answers")


def test_the_equivalence_workload_holds_a_session_the_fence_keeps_out(tmp_path):
    """The equivalence workload must hold a session the fence keeps out, and one it keeps in."""
    answers = _answers(RepositoryScope, tmp_path)
    sibling_cwd = _equivalence_sessions(tmp_path)[_SIBLING_OF_FENCED]["meta"]["cwd"]
    assert_equal(Path(sibling_cwd).parent.name, "checkout-1", "the sibling moved out of checkout-1")
    assert_equal(
        (answers[_SIBLING_OF_FENCED], answers[-1]), (True, False), "the fence did not fire"
    )


# The checkout control runs at 3.70 times and the session control at 2.41 times, so the session
# control clears the 2.2 bound by 0.21 only; if linear work grows heavier, it fails as
# "DID NOT RAISE" and not silently.
@pytest.mark.parametrize("axis", sorted(_MATCH_MUTANTS))
def test_the_match_bound_fails_when_the_quadratic_shape_comes_back(axis, tmp_path):
    """Negative control: the same check, on matching with one quadratic cost put in."""
    with pytest.raises(AssertionError, match=f"matching is not linear in the {axis}"):
        _assert_match_steps_double(_mutant(*_MATCH_MUTANTS[axis]), tmp_path, axis)


def test_a_scope_built_from_lists_keeps_add_and_reject_consistent(tmp_path):
    kept = ScopeRoot(tmp_path / "kept", "main", "seed")
    gone = RejectedRoot(tmp_path / "gone", "seed")
    scope = RepositoryScope(included=[kept], rejected=[gone])
    scope.add(ScopeRoot(kept.path, "worktree", "again"))
    scope.reject(kept.path, "already included")
    scope.reject(gone.path, "already rejected")
    unchanged = ([*scope.included], [*scope.rejected])
    scope.add(ScopeRoot(gone.path, "worktree", "joined"))
    joined = (scope.paths, scope.rejected)
    assert (unchanged, joined) == (([kept], [gone]), ([kept.path, gone.path], []))
