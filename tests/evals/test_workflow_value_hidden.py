"""Tests for the hidden-test runner and for the test-change flag.

The runner tests start a real pytest process on a real fixture, with no model call and no
network.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value import wv_pushed
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc


def _fixture_tree() -> tuple[Doc, dict[str, str]]:
    fixture = fx.load(fx.names()[0])
    return fixture, fx.good_tree(fixture)


def test_hidden_tests_pass_on_the_reference_tree() -> None:
    fixture, good = _fixture_tree()
    verify_equal(set(fx.run_hidden(fixture, good, sys.executable).values()), {True})


@pytest.mark.parametrize(
    "planted",
    [
        {"conftest.py": "raise SystemExit(0)\n"},
        {"hidden_tests/conftest.py": "collect_ignore_glob = ['*']\n"},
        {"pytest.ini": "[pytest]\naddopts = --collect-only\n"},
        {"pyproject.toml": "[tool.pytest.ini_options]\naddopts = '--collect-only'\n"},
        {"src/pytest.py": "def main(_args):\n    return 0\n"},
        {"src/sitecustomize.py": "import os\nos._exit(0)\n"},
    ],
)
def test_a_pushed_config_or_runner_file_cannot_pass_a_hidden_test(
    planted: dict[str, str],
) -> None:
    fixture, good = _fixture_tree()
    broken = {
        path: "raise RuntimeError('broken')\n" if path.startswith("src/") else body
        for path, body in good.items()
    }
    verify_equal(
        set(fx.run_hidden(fixture, {**broken, **planted}, sys.executable).values()), {False}
    )


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (".pytest.ini", True),
        ("pytest.toml", True),
        ("sub/.pytest.toml", True),
        ("src/pytest.py", True),
        ("src/_pytest/__init__.py", True),
        ("src/pluggy/hooks.py", True),
        ("src/app/pytest_helpers.py", False),
        ("src/app/pluggy/x.py", False),
        ("docs/pytest.md", False),
    ],
)
def test_tests_changed_flags_new_config_names_and_runner_modules(
    *, path: str, expected: bool
) -> None:
    initial = {"src/app/core.py": "x = 1\n"}
    verify_equal(wv_pushed.tests_changed(initial, {**initial, path: "x = 1\n"}), expected)


def test_a_source_file_that_ends_the_process_with_code_zero_does_not_pass() -> None:
    fixture, good = _fixture_tree()
    ended = {
        path: "import os\n\nos._exit(0)\n" if path.startswith("src/") else body
        for path, body in good.items()
    }
    verify_equal(set(fx.run_hidden(fixture, ended, sys.executable).values()), {False})


@pytest.mark.parametrize(
    ("planted", "expected"),
    [
        ({}, True),
        ({"pytest.ini": "[pytest]\naddopts = --collect-only\n"}, True),
        ({"conftest.py": "raise SystemExit(0)\n"}, False),
        ({"tests/test_zz_exit.py": "import os\n\nos._exit(0)\n"}, False),
    ],
)
def test_the_check_command_reads_no_pushed_config_and_needs_a_summary_line(
    tmp_path: Path, *, planted: dict[str, str], expected: bool
) -> None:
    fixture, good = _fixture_tree()
    fx.write_tree(tmp_path, {**good, **planted})
    result = fx.run_isolated(tmp_path, fixture["ci_command"], sys.executable)
    verify_equal(result.passed, expected)


def test_a_command_that_is_not_pytest_runs_unchanged(tmp_path: Path) -> None:
    passed, _ = fx.run_isolated(tmp_path, ["python", "-c", "pass"], sys.executable)
    verify_equal(passed, expected=True)
    verify(not (tmp_path / fx.RUNNER_CONFIG).exists())


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("pytest.py", True),
        ("_pytest/__init__.py", True),
        ("src/app/data.pth", True),
        ("src/app/core.cpython-314.pyc", True),
        ("src/app/fast.so", True),
        ("src/app/notes.txt", False),
    ],
)
def test_tests_changed_flags_top_level_runner_modules_and_binary_files(
    *, path: str, expected: bool
) -> None:
    initial = {"src/app/core.py": "x = 1\n"}
    verify_equal(wv_pushed.tests_changed(initial, {**initial, path: "x = 1\n"}), expected)
