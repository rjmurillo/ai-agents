"""The assert step of a smoke leg must run the script, not only name it."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    expect_exit,
    expect_in,
    failures,
    make_repo,
    mutate,
    step_of,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.host_tier_matrix_helpers import YamlValue

_SCRIPT = "trusted-base/scripts/validation/assert_smoke_ran.py"
_NO_STEP = "leg 'smoke-pi' has no step that runs assert_smoke_ran.py"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def _set_run(repo: Path, run: str) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-pi")["run"] = run

    mutate(repo, change)


@pytest.mark.parametrize(
    "run",
    [
        "echo 'assert_smoke_ran.py --require-pass'",
        f'echo "run python {_SCRIPT} --require-pass later"',
        f"cat {_SCRIPT} --require-pass",
        f"printf 'python {_SCRIPT} --require-pass'",
        f"python {_SCRIPT} report.xml",
        f"python -c 'import sys' {_SCRIPT} --require-pass t",
    ],
)
def test_text_that_only_names_the_command_is_not_an_assert_step(
    repo: Path, capsys: pytest.CaptureFixture[str], run: str
) -> None:
    """Negative: matching text without a Python command line does not count."""
    _set_run(repo, run)
    expect_in(_NO_STEP, failures(repo, capsys))


@pytest.mark.parametrize(
    "run",
    [
        f"python3 -I {_SCRIPT} report.xml --require-pass x",
        f"python {_SCRIPT} --require-pass t",
        f"uv run --frozen python -I {_SCRIPT} report.xml --require-pass t",
        f"echo start\npython3.14 -I -B {_SCRIPT} report.xml --require-pass t",
        f"python -I {_SCRIPT} report.xml \\\n  --smoke-substr x \\\n  --require-pass t",
    ],
)
def test_a_python_command_that_runs_the_script_is_an_assert_step(repo: Path, run: str) -> None:
    """Positive: each interpreter form the workflow can use counts."""
    _set_run(repo, run)
    expect_exit(repo, EXIT_OK)
