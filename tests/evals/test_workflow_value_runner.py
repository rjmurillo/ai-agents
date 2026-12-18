"""Tests for the command runner of the harness and its time-limit wrapper."""

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest

from evals.workflow_value import wv_arms, wv_attempts, wv_freeze, wv_run_exec
from evals.workflow_value.forge import proc, runner
from tests import bash_runner
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    from evals.workflow_value.wv_types import Json

HARNESS = Path(runner.__file__).resolve().parents[1]
SLEEPER = [sys.executable, "-c", "import time; print('partial', flush=True); time.sleep(30)"]


def _late(
    output: str | bytes | None, stderr: str | bytes | None, seen: list[tuple[Json, ...]]
) -> Callable[..., runner.CommandResult]:
    """Build a fake `run_command` that records its start and gives the backstop timeout.

    Returns:
        The fake `run_command`.
    """

    def late(
        args: list[str],
        *,
        cwd: Path | None,
        env: dict[str, str] | None,
        timeout: int | None,
        stdin_text: str | None,
    ) -> runner.CommandResult:
        seen.append((cwd, env, timeout, stdin_text))
        raise runner.RunTimeout(args, timeout or 0, output=output, stderr=stderr)

    return late


def test_bash_runner_re_exports_the_harness_runner() -> None:
    verify(bash_runner.run_command is runner.run_command)
    verify(bash_runner.run_attached is runner.run_attached)
    verify(bash_runner.CommandResult is runner.CommandResult)


def test_run_command_captures_text_output() -> None:
    done = runner.run_command([sys.executable, "-c", "print('hi')"])
    verify_equal((done.returncode, done.stdout.strip()), (0, "hi"))


def test_run_attached_leaves_the_output_to_the_caller(
    capfd: pytest.CaptureFixture[str],
) -> None:
    done = runner.run_attached([sys.executable, "-c", "print('inherited')"])
    verify_equal((done.returncode, done.stdout, done.stderr), (0, None, None))
    verify_equal(capfd.readouterr().out.strip(), "inherited")


def test_run_attached_gives_the_child_the_stdin_of_the_caller(
    capfd: pytest.CaptureFixture[str],
) -> None:
    read_end, write_end = os.pipe()
    os.write(write_end, b"from the caller\n")
    os.close(write_end)
    saved = os.dup(0)
    os.dup2(read_end, 0)
    try:
        code = "import sys; print(sys.stdin.read().strip())"
        done = runner.run_attached([sys.executable, "-c", code])
    finally:
        os.dup2(saved, 0)
        os.close(saved)
        os.close(read_end)
    verify_equal(done.returncode, 0)
    verify_equal(capfd.readouterr().out.strip(), "from the caller")


def test_run_attached_passes_cwd_and_env(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    code = "import os; print(os.getcwd(), os.environ['WV_MARK'])"
    runner.run_attached(
        [sys.executable, "-c", code], cwd=tmp_path, env={**os.environ, "WV_MARK": "x"}
    )
    verify_equal(capfd.readouterr().out.strip(), f"{tmp_path.resolve()} x")


def test_run_command_has_no_capture_parameter() -> None:
    with pytest.raises(TypeError):
        cast("Any", runner.run_command)(["true"], capture=False)


def test_run_command_accepts_no_time_limit() -> None:
    done = runner.run_command([sys.executable, "-c", "pass"], timeout=None)
    verify_equal(done.returncode, 0)


def test_run_command_raises_the_exported_type_when_the_limit_passes() -> None:
    with pytest.raises(runner.RunTimeout):
        runner.run_command(SLEEPER, timeout=1)


def test_proc_run_turns_the_backstop_limit_into_a_timed_out_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[Json, ...]] = []
    monkeypatch.setattr(proc, "run_command", _late(b"part", b"warn", seen))
    done = proc.run(["true"], tmp_path, {"K": "v"}, limit=1, stdin_text="in")
    verify_equal(seen, [(tmp_path, {"K": "v"}, 71, "in")])
    verify(proc.timed_out(done))
    verify_equal((done.returncode, done.stdout, done.stderr), (124, "part", "warn"))


def test_proc_run_keeps_text_partial_output_and_maps_none_to_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proc, "run_command", _late("text part", None, []))
    done = proc.run(["true"], tmp_path, dict(os.environ), limit=1)
    verify_equal((done.stdout, done.stderr), ("text part", ""))


def test_proc_run_passes_an_unfinished_command_back_without_raising(tmp_path: Path) -> None:
    done = proc.run([sys.executable, "-c", "pass"], tmp_path, dict(os.environ), limit=5)
    verify_equal(done.returncode, 0)
    verify(not proc.timed_out(done))


def test_execute_reads_the_backstop_limit_as_a_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = iter([0.0, 500.0])

    monkeypatch.setattr(proc, "run_command", _late(b"{}\n", None, []))
    monkeypatch.setattr("evals.workflow_value.wv_run_exec.time.monotonic", lambda: next(clock))
    launch = wv_arms.Launch(["cli"], {}, None, None)
    code, timed_out, seconds = wv_run_exec.execute(launch, tmp_path, 100.0, tmp_path)
    verify_equal((code, timed_out, seconds), (None, True, 500.0))
    verify_equal((tmp_path / "stream.jsonl").read_text(encoding="utf-8"), "{}\n")


def test_the_version_probe_reads_the_backstop_limit_without_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(proc, "run_command", _late(b"claude 1.2.3", None, []))
    verify_equal(wv_attempts.version_text(["claude", "--version"]), "claude 1.2.3")


def test_the_freeze_manifest_covers_the_runner_and_stores_no_separate_runner_hash(
    tmp_path: Path,
) -> None:
    repo = Path(runner.__file__).resolve().parents[3]
    verify("evals/workflow_value/forge/runner.py" in wv_freeze.manifest(repo))
    verify(not hasattr(wv_freeze, "RUNNER"))
    protocol = tmp_path / "protocol.json"
    protocol.write_text('{"status": "draft"}', encoding="utf-8")
    verify("runner_sha256" not in wv_freeze.freeze_identity(protocol, repo))


def _absolute_import_roots(tree: ast.AST) -> set[str]:
    """Collect the first name of every absolute import in `tree`.

    Returns:
        The top-level module names, such as `tests` for `from tests.a import b`.
    """
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            roots.add((node.module or "").split(".")[0])
    return roots


def _imports_tests(path: Path) -> bool:
    return "tests" in _absolute_import_roots(ast.parse(path.read_text(encoding="utf-8")))


def test_the_import_finder_sees_each_form_of_a_tests_import(tmp_path: Path) -> None:
    for body in ("import tests\n", "from tests import x\n", "from tests.a import b\n"):
        path = tmp_path / "sample.py"
        path.write_text(body, encoding="utf-8")
        verify(_imports_tests(path), body)
    path.write_text("from . import tests_helper\nimport os\n", encoding="utf-8")
    verify(not _imports_tests(path))


MIN_FILES = 20


def test_no_harness_file_imports_tests() -> None:
    files = sorted(HARNESS.rglob("*.py"))
    verify(len(files) > MIN_FILES, "the harness file scan found too few files")
    offenders = [str(path.relative_to(HARNESS)) for path in files if _imports_tests(path)]
    verify_equal(offenders, [])
