"""Ratchet-down guards for the C901 half of the baseline in pyproject.toml.

ruff's C90 rule landed with a baseline, so code that failed it on main still
passes. The baseline must only shrink:
``[tool.ruff.lint.extend-per-file-ignores]`` holds only the C901 baseline, every
entry must name one tracked file that still has a C901 violation, and the
table's length is pinned, so adding an entry fails until a reviewer sees the
constant move. The over-limit functions inside those files are pinned by
(path, name), so a swap inside one file fails too. The mypy half lives in
``tests/test_mypy_strict_baseline.py``.
"""

from __future__ import annotations

from collections import Counter
from typing import TypeVar

import pytest

from tests.c901_baseline_pin import C901_BASELINE_FUNCTIONS
from tests.strict_baseline_helpers import (
    _GLOB_CHARS,
    EXPECTED_C901_BASELINE_ENTRIES,
    GENERATED_MIRROR_C90_GLOBS,
    REPO_ROOT,
    _c901_violating_files,
    _c901_violation_functions,
    _load_pyproject,
    _tracked_python_files,
    c901_baseline,
    c901_violation_functions,
    describe_c901_function_drift,
    malformed_c901_entries,
    pinned_c901_functions,
    stale_c901_entries,
)

_T = TypeVar("_T")


def test_c901_baseline_entries_are_single_file_c901_waivers() -> None:
    baseline = c901_baseline(_load_pyproject())

    assert baseline, "the C901 baseline table is missing or empty"
    assert malformed_c901_entries(baseline) == []


def test_c901_baseline_is_sorted_so_removals_diff_cleanly() -> None:
    paths = list(c901_baseline(_load_pyproject()))

    assert paths == sorted(paths)


def test_c901_baseline_has_no_stale_entries() -> None:
    pyproject = _load_pyproject()
    baseline = c901_baseline(pyproject)
    max_complexity = pyproject["tool"]["ruff"]["lint"]["mccabe"]["max-complexity"]
    tracked = _tracked_python_files()
    present = [path for path in baseline if path in set(tracked)]

    violating = _c901_violating_files(present, max_complexity)
    stale = stale_c901_entries(baseline, tracked, violating)

    assert stale == {}, (
        f"{len(stale)} of {len(baseline)} C901 baseline entries are stale; delete "
        f"them from [tool.ruff.lint.extend-per-file-ignores]: {stale}"
    )


def test_c901_baseline_length_matches_the_pinned_constant() -> None:
    baseline = c901_baseline(_load_pyproject())

    assert len(baseline) == EXPECTED_C901_BASELINE_ENTRIES, (
        f"[tool.ruff.lint.extend-per-file-ignores] holds {len(baseline)} entries, pinned "
        f"at {EXPECTED_C901_BASELINE_ENTRIES}. Lower the constant when you delete an "
        "entry; never raise it. New code must be under max-complexity, not added here."
    )


def test_c901_baseline_functions_match_the_pinned_table() -> None:
    # Equal multisets have equal totals, so this also replaces the old scalar
    # count of over-limit functions.
    pyproject = _load_pyproject()
    baseline = c901_baseline(pyproject)
    max_complexity = pyproject["tool"]["ruff"]["lint"]["mccabe"]["max-complexity"]
    tracked = set(_tracked_python_files())
    present = [path for path in baseline if path in tracked]

    drift = describe_c901_function_drift(
        _c901_violation_functions(present, max_complexity), pinned_c901_functions()
    )

    if drift:
        pytest.fail(
            f"the {len(present)} files in [tool.ruff.lint.extend-per-file-ignores] differ "
            f"from C901_BASELINE_FUNCTIONS at max-complexity {max_complexity}:\n{drift}"
        )


def test_no_per_file_ignores_entry_waives_c901() -> None:
    lint = _load_pyproject()["tool"]["ruff"]["lint"]
    ignores = {path: list(codes) for path, codes in lint.get("per-file-ignores", {}).items()}

    assert ignores, "the per-file-ignores table is missing or empty"
    waiving_c901 = sorted(path for path, codes in ignores.items() if "C901" in codes)
    assert waiving_c901 == [], (
        "these [tool.ruff.lint.per-file-ignores] entries waive C901, which hides a "
        f"complexity violation from the shrink-only baseline: {waiving_c901}. Fix the "
        "function, or add one file to [tool.ruff.lint.extend-per-file-ignores] where "
        "the length and stale-entry tests see it."
    )
    # Only the generated mirrors waive the whole C90 family, and only as globs:
    # each repeats a tree whose canonical sources carry the baseline entries.
    family = {path for path, codes in ignores.items() if "C90" in codes}
    assert sorted(family - GENERATED_MIRROR_C90_GLOBS) == [], (
        "these per-file-ignores entries waive the C90 family outside the generated "
        f"mirror globs, which the baseline does not cover: {sorted(family)}"
    )
    assert all(_GLOB_CHARS & set(path) for path in family), (
        f"a C90 family waiver must target a mirror glob, not one file: {sorted(family)}"
    )


def test_stale_c901_entries_empty_when_every_entry_still_violates() -> None:
    assert stale_c901_entries(["a.py", "b.py"], ["a.py", "b.py"], ["a.py", "b.py"]) == {}


def test_stale_c901_entries_flags_fixed_file() -> None:
    assert stale_c901_entries(["a.py", "b.py"], ["a.py", "b.py"], ["a.py"]) == {
        "b.py": "no C901 violation left"
    }


def test_stale_c901_entries_flags_deleted_file_before_violation_check() -> None:
    assert stale_c901_entries(["gone.py"], ["a.py"], []) == {"gone.py": "not a tracked file"}


def test_stale_c901_entries_empty_baseline_is_clean() -> None:
    assert stale_c901_entries([], ["a.py"], ["a.py"]) == {}


def test_malformed_c901_entries_flags_other_codes_and_globs() -> None:
    baseline = {
        "ok.py": ["C901"],
        "extra.py": ["C901", "E501"],
        "family.py": ["C90"],
        "scripts/**/*.py": ["C901"],
    }

    assert malformed_c901_entries(baseline) == ["extra.py", "family.py", "scripts/**/*.py"]


def _expect_equal(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _c901_record(path: str, name: str, code: str | None = "C901") -> dict[str, str | None]:
    return {
        "code": code,
        "filename": str(REPO_ROOT / path),
        "message": f"`{name}` is too complex (20 > 15)",
    }


def test_c901_violation_functions_keys_each_c901_record_by_path_and_name() -> None:
    # One C901 record per over-limit function counts. A record with another
    # code, a null code (a ruff syntax error), or no code at all does not.
    no_code = _c901_record("d.py", "other")
    del no_code["code"]
    records = [
        _c901_record("a.py", "first"),
        _c901_record("a.py", "second"),
        _c901_record("b.py", "other", code="E999"),
        _c901_record("c.py", "other", code=None),
        no_code,
    ]

    _expect_equal(c901_violation_functions(records), {("a.py", "first"): 1, ("a.py", "second"): 1})


def test_c901_violation_functions_empty_input_is_empty() -> None:
    _expect_equal(c901_violation_functions([]), {})


def test_c901_violation_functions_counts_a_repeated_name_in_one_file_twice() -> None:
    records = [_c901_record("a.py", "run"), _c901_record("a.py", "run")]

    _expect_equal(c901_violation_functions(records), {("a.py", "run"): 2})


def test_c901_violation_functions_keys_an_unreadable_message_so_the_pin_fails() -> None:
    # A ruff message change must fail the pin, not drop the function from it.
    record = _c901_record("a.py", "run")
    record["message"] = "too complex"

    live = c901_violation_functions([record])
    drift = describe_c901_function_drift(live, Counter())

    if "unreadable C901 message: too complex" not in drift:
        pytest.fail(f"the unreadable message is not named: {drift!r}")


def test_c901_function_drift_is_empty_when_the_scan_equals_the_pin() -> None:
    pinned = Counter({("a.py", "first"): 1, ("b.py", "run"): 2})

    _expect_equal(describe_c901_function_drift(Counter(pinned), pinned), "")


def test_c901_function_drift_names_a_same_file_swap_the_count_pin_cannot_see() -> None:
    # Split `old_fn` (fixed) and add over-limit `new_fn` in the same waived
    # file: one name out, one in, the total stays 1. A scalar count passes this.
    pinned = Counter({("a.py", "old_fn"): 1})
    live = c901_violation_functions([_c901_record("a.py", "new_fn")])

    _expect_equal(sum(live.values()), sum(pinned.values()))
    drift = describe_c901_function_drift(live, pinned)
    if "new over-limit function 'new_fn' in a.py" not in drift:
        pytest.fail(f"the added function is not named: {drift!r}")
    if "fixed function 'old_fn' in a.py" not in drift or "remove it from the pin" not in drift:
        pytest.fail(f"the removed function is not named with the removal fix: {drift!r}")


def test_c901_function_drift_flags_a_second_same_named_function() -> None:
    pinned = Counter({("a.py", "run"): 1})
    live = c901_violation_functions([_c901_record("a.py", "run"), _c901_record("a.py", "run")])

    drift = describe_c901_function_drift(live, pinned)

    if "new over-limit function 'run' in a.py" not in drift:
        pytest.fail(f"the second same-named function is not named: {drift!r}")


def test_c901_function_pin_table_is_sorted_and_names_are_sorted() -> None:
    paths = list(C901_BASELINE_FUNCTIONS)

    if paths != sorted(paths):
        pytest.fail("C901_BASELINE_FUNCTIONS paths are not sorted")
    unsorted = [
        path for path, names in C901_BASELINE_FUNCTIONS.items() if list(names) != sorted(names)
    ]
    if unsorted:
        pytest.fail(f"C901_BASELINE_FUNCTIONS names are not sorted in: {unsorted}")


def test_c901_function_pin_table_covers_exactly_the_baseline_files() -> None:
    baseline = c901_baseline(_load_pyproject())

    if sorted(C901_BASELINE_FUNCTIONS) != sorted(baseline):
        pytest.fail(
            "C901_BASELINE_FUNCTIONS files differ from [tool.ruff.lint.extend-per-file-ignores]: "
            f"{sorted(set(C901_BASELINE_FUNCTIONS) ^ set(baseline))}"
        )


def test_c901_baseline_reads_missing_table_as_empty() -> None:
    assert c901_baseline({}) == {}
    assert c901_baseline({"tool": {"ruff": {"lint": {}}}}) == {}
