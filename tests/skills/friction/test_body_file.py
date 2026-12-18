"""The body file file_issue reads: containment, and the validated text it forwards."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import (
    MILESTONE,
    FakeRunner,
    file_with,
    write_body,
)
from tests.skills.friction.friction_bodies import ISSUE_8207, VALID_MEASURED
from tests.skills.friction.skill_modules import file_issue, gh_runner, validate_issue


def test_the_filed_body_is_the_validated_text_not_the_path(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 0)
    create = runner.args_for("new_issue.py")
    expect("--body-file" not in create, "new_issue.py would read the file a second time")
    expect(f"--body={VALID_MEASURED}" in create, "the validated text did not reach new_issue.py")


def test_a_body_file_changed_after_validation_is_not_what_gets_filed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_body(tmp_path, VALID_MEASURED)
    validate = file_issue.validate

    def validate_then_tamper(body: str) -> validate_issue.Result:
        result = validate(body)
        Path(path).write_text(ISSUE_8207, encoding="utf-8")
        return result

    monkeypatch.setattr(file_issue, "validate", validate_then_tamper)
    runner = FakeRunner()
    expect_equal(
        file_issue.main(["--title", "T", "--body-file", path, *MILESTONE], runner=runner), 0
    )
    create = runner.args_for("new_issue.py")
    expect(f"--body={VALID_MEASURED}" in create, "the filed body is not the validated body")
    expect(not any(ISSUE_8207[:40] in arg for arg in create), "the tampered text was forwarded")


def test_new_issue_reads_the_forwarded_body_with_its_own_parser() -> None:
    script = gh_runner.PLUGIN_ROOT / gh_runner.ISSUE_SCRIPT_DIR / gh_runner.SCRIPT_NEW_ISSUE
    saved_path = list(sys.path)
    try:
        parser = runpy.run_path(str(script), run_name="new_issue_probe")["build_parser"]()
    finally:
        sys.path[:] = saved_path
    body = "- starts with a dash\n<!-- friction-key: x -->\nline\n"
    args = parser.parse_args(["--title", "T", f"--body={body}", "--source", "agent"])
    expect_equal((args.body, args.body_file), (body, ""))


OUTSIDE_FILE = Path("/etc/hostname")


@pytest.mark.skipif(not OUTSIDE_FILE.is_file(), reason="needs a readable file outside the roots")
@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
@pytest.mark.parametrize("via_symlink", [False, True])
def test_a_body_file_outside_the_approved_roots_is_refused_before_any_call(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    dry_run: list[str],
    *,
    via_symlink: bool,
) -> None:
    target = OUTSIDE_FILE
    if via_symlink:
        target = tmp_path / "body.md"
        try:
            target.symlink_to(OUTSIDE_FILE)
        except OSError:
            pytest.skip("symlinks are not available")
    runner = FakeRunner()
    code = file_issue.main(
        ["--title", "T", "--body-file", str(target), *MILESTONE, *dry_run], runner=runner
    )
    expect_equal(code, 2)
    expect_equal(runner.calls, [])
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect("body file must be under" in captured.err, captured.err)


def test_a_body_file_under_an_approved_root_still_files(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 0)
    expect(f"--body={VALID_MEASURED}" in runner.args_for("new_issue.py"), "body not forwarded")


def test_reading_the_body_file_leaves_sys_path_as_it_was(tmp_path: Path) -> None:
    before = list(sys.path)
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, "--dry-run"), 0)
    expect_equal(runner.calls, [])
    expect_equal(sys.path, before)


def _fake_lib_root(root: Path, validation_source: str) -> Path:
    package = root / "lib" / "github_core"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "validation.py").write_text(validation_source, encoding="utf-8")
    return root


def _forget_github_core(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Load the real module first, so the teardown puts it back instead of leaving a fake.
    expect_equal(file_with(tmp_path, FakeRunner(), "--dry-run"), 0)
    for name in [m for m in sys.modules if m == "github_core" or m.startswith("github_core.")]:
        monkeypatch.delitem(sys.modules, name)


REFUSE_ALL = (
    "def is_allowed_body_file_path(path):\n"
    "    return False\n"
    "def read_body_file_text(path, base=None, *, allow_git_dir=False):\n"
    "    raise OSError('unreachable')\n"
)


@pytest.mark.parametrize("made", ["other-plugin", "other-plugin/lib"])
def test_a_plugin_root_without_github_core_falls_back_to_the_scripts_own_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, made: str
) -> None:
    other_plugin = tmp_path / "other-plugin"
    (tmp_path / made).mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(other_plugin))
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 0)
    expect("new_issue.py" in runner.scripts(), "the issue was not created")


def test_the_copilot_plugin_root_is_read_before_the_claude_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _forget_github_core(tmp_path, monkeypatch)
    copilot_root = _fake_lib_root(tmp_path / "copilot-plugin", REFUSE_ALL)
    monkeypatch.setenv("COPILOT_PLUGIN_ROOT", str(copilot_root))
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(gh_runner.PLUGIN_ROOT))
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 2)
    expect_equal(runner.calls, [])
    expect("body file must be under" in capsys.readouterr().err, "the Copilot root was not used")


def test_no_root_with_github_core_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(file_issue, "PLUGIN_ROOT", tmp_path / "no-plugin")
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 2)
    expect_equal(runner.calls, [])
    err = capsys.readouterr().err
    expect("lib/github_core not found" in err, err)
    expect("COPILOT_PLUGIN_ROOT" in err and "CLAUDE_PLUGIN_ROOT" in err, err)


def test_a_github_core_that_does_not_import_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _forget_github_core(tmp_path, monkeypatch)
    broken = _fake_lib_root(tmp_path / "broken-plugin", "raise ImportError('broken lib')\n")
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(broken))
    before = list(sys.path)
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 2)
    expect_equal(runner.calls, [])
    expect("cannot load github_core.validation" in capsys.readouterr().err, "no load error")
    expect_equal(sys.path, before)


def test_the_plugin_root_variable_names_the_lib_directory_to_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(gh_runner.PLUGIN_ROOT))
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 0)
    expect("new_issue.py" in runner.scripts(), "the issue was not created")


def test_without_the_plugin_root_variable_the_scripts_own_root_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    before = list(sys.path)
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 0)
    expect_equal(sys.path, before)
