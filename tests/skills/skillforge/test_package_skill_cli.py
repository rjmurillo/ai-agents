"""CLI contract of skillforge package_skill.py: argparse help and stderr failures."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in
from tests.lib.python_process import run_python

if TYPE_CHECKING:
    from subprocess import CompletedProcess

SCRIPT = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "claude"
    / "skills"
    / "skillforge"
    / "scripts"
    / "package_skill.py"
)


def run(
    *args: str, cwd: Path | None = None, env: dict[str, str] | None = None
) -> CompletedProcess[str]:
    return run_python(str(SCRIPT), *args, cwd=cwd, env=env, errors="replace")


def test_help_exits_zero_and_lists_examples_and_exit_codes() -> None:
    result = run("--help")

    assert result.returncode == 0
    assert "examples:" in result.stdout
    assert "exit codes:" in result.stdout
    assert "packaging skill" not in result.stdout.lower()


def test_missing_argument_exits_two_with_usage_on_stderr() -> None:
    result = run()

    assert result.returncode == 2
    assert result.stdout == ""
    assert "usage:" in result.stderr


def test_unknown_flag_exits_two() -> None:
    assert run("--bogus").returncode == 2


def test_failed_package_reports_the_error_on_stderr(tmp_path: Path) -> None:
    result = run(str(tmp_path / "absent-skill"), cwd=tmp_path)

    assert result.returncode == 1
    assert "Please fix the errors" in result.stderr
    assert "Please fix the errors" not in result.stdout


def _package(home: Path, extra_frontmatter: str) -> CompletedProcess[str]:
    # Package a demo skill from a temporary home, the only place the script reads from.
    skill = home / ".claude" / "skills" / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Demo skill with enough words.\nlicense: MIT\n"
        f"{extra_frontmatter}---\n\nBody with model: text.\n",
        encoding="utf-8",
    )
    return run(str(skill), cwd=home, env={**os.environ, "HOME": str(home)})


def test_package_names_the_fields_an_upload_rejects(tmp_path: Path) -> None:
    result = _package(tmp_path, "version: 1.0.0\nargument-hint: '[issue]'\n")

    expect(result.returncode == 0, result.stderr)
    expect_in("reject these frontmatter fields: argument-hint, version.", result.stderr)
    expect((tmp_path / "demo.skill").is_file(), "no demo.skill in the working directory")


@pytest.mark.parametrize("extra", ["", "metadata:\n  version: 1.0.0\n"], ids=["plain", "nested"])
def test_package_prints_no_note_for_upload_safe_fields(tmp_path: Path, extra: str) -> None:
    result = _package(tmp_path, extra)

    expect_equal((result.returncode, result.stderr), (0, ""))
