"""An `--agent` pass saves the run traces and deletes the host temp folder."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.test_agent_cases_aggregate import _host_result, _write
from tests.test_agent_cases_run import _argv, _load, _repo, run

RUN_FOLDER = "claude-eval-abc123"
TRACE = '{"type": "result"}\n'


def _host_run(folder: Path) -> Path:
    """Write one run folder with the permissions that the host leaves.

    Returns:
        The trace file.
    """
    root = folder / RUN_FOLDER
    for name in ("sealed/home", "out"):
        (root / name).mkdir(parents=True)
    trace = root / "out" / "trace.jsonl"
    trace.write_text(TRACE, encoding="utf-8")
    (root / "sealed").chmod(0)
    root.chmod(0o500)
    return trace


def _pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *tail: str, timed_out: str | None = None
) -> SimpleNamespace:
    """Run one `--agent` pass against a fake host.

    Returns:
        The exit code, the temp folder of the host, and the trace path that the aggregate
        step reads.
    """
    system = tmp_path / "system"
    system.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(system))
    monkeypatch.setenv("TMPDIR", str(system))
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")
    runner = _load("skills_run_host_temp", "evals/skills/run.py")
    seen = SimpleNamespace(code=None, box=None, at_aggregate=None, system=system)

    def fake_host(_cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, str | None]:
        seen.box = Path(os.environ["TMPDIR"])
        seen.trace = _host_run(seen.box)
        case = {"arms": {"with": [{"tracePath": str(seen.trace)}]}}
        (out / "result.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
        if timed_out:
            (out / "result.json").rename(out / "result.timeout.json")
        return SimpleNamespace(returncode=0, stdout="", stderr=""), timed_out

    def store(*_args: object, **_kwargs: object) -> int:
        result = json.loads((tmp_path / "work" / "result.json").read_text(encoding="utf-8"))
        seen.at_aggregate = Path(result["cases"][0]["arms"]["with"][0]["tracePath"])
        return 0

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    monkeypatch.setattr(run, "store_aggregate", store)
    argv = [a for a in _argv(tmp_path, "--agent", "qa", tail=tail) if a != "--dry-run"]
    seen.code = run.main(argv)
    return seen


def test_the_aggregate_reads_the_saved_trace_and_the_folder_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _pass(tmp_path, monkeypatch)
    verify_equal(seen.code, 0)
    verify_equal(list(seen.system.iterdir()), [])
    verify_equal(seen.at_aggregate, tmp_path / "work" / "traces" / f"{RUN_FOLDER}.jsonl")
    verify_equal(seen.at_aggregate.read_text(encoding="utf-8"), TRACE)
    verify_equal(os.environ["TMPDIR"], str(seen.system))


def test_the_real_aggregate_classifies_a_run_after_the_folder_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    system, out = tmp_path / "system", tmp_path / "out"
    system.mkdir()
    out.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(system))
    answer = {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}
    use = {"role": "assistant", "content": [{"type": "tool_use"}]}
    with run.host_temp.host_temp(out):
        trace = _host_run(Path(os.environ["TMPDIR"]))
        lines = [json.dumps({"message": message}) for message in (use, use, answer)]
        trace.write_text("\n".join(lines) + "\n", encoding="utf-8")
        _host_result(out, str(trace))
    verify_equal(list(system.iterdir()), [])
    verify_equal(_write(out), 0)
    stored = json.loads((out / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    record = stored["cases"][0]["arms"]["with"][0]
    verify_equal(record["skilloptClass"], "genuine")
    verify_equal(record["tracePath"], f"traces/{RUN_FOLDER}.jsonl")


def test_a_timed_out_pass_saves_the_trace_and_deletes_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _pass(tmp_path, monkeypatch, timed_out="host timeout")
    verify_equal(seen.at_aggregate, None)
    verify_equal(list(seen.system.iterdir()), [])
    verify((tmp_path / "work" / "traces" / f"{RUN_FOLDER}.jsonl").is_file())


def test_the_folder_stays_when_the_operator_sends_keep_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _pass(tmp_path, monkeypatch, "--", "--keep-temp")
    verify_equal(seen.box, seen.system)
    verify(seen.trace.is_file(), "the pass deleted a folder that the operator asked to keep")


def test_the_folder_stays_when_the_traces_cannot_be_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The folder then holds the only copy, and the aggregate step still finds the trace."""
    out = tmp_path / "work"

    def full_disk(*_args: object, **_kwargs: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(run.host_temp, "shutil", SimpleNamespace(copyfile=full_disk))
    seen = _pass(tmp_path, monkeypatch)
    verify_equal(seen.code, 0)
    verify_equal(seen.at_aggregate, seen.trace)
    verify(seen.trace.is_file(), "the pass deleted the only copy of the trace")
    verify(f"FAILED: cannot save the traces, kept {seen.box}" in capsys.readouterr().err)
    verify(not list(out.glob("*.part")))


@pytest.mark.parametrize(
    "trace", ["claude-eval-new/log/trace.jsonl", "claude-eval-a/out/gone.jsonl", "\0"]
)
def test_the_folder_stays_when_the_result_names_a_trace_with_no_copy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    trace: str,
) -> None:
    """A host with another folder layout must not lose its traces."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    result = tmp_path / "result.json"
    with run.host_temp.host_temp(tmp_path):
        box = Path(os.environ["TMPDIR"])
        result.write_text(json.dumps({"tracePath": f"{box}/{trace}"}), encoding="utf-8")
        before = result.read_bytes()
    verify(box.is_dir(), "the pass deleted a trace that has no copy")
    verify_equal(result.read_bytes(), before)
    verify(f"kept {box}" in capsys.readouterr().err)


def test_a_failed_change_of_the_result_keeps_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "work"

    def refuse(_self: Path, _target: Path) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(run.host_temp.Path, "replace", refuse)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    out.mkdir()
    with run.host_temp.host_temp(out):
        trace = _host_run(Path(os.environ["TMPDIR"]))
        (out / "result.json").write_text(json.dumps({"tracePath": str(trace)}), encoding="utf-8")
    verify(trace.is_file(), "the pass deleted the folder that result.json still names")
    verify("FAILED: cannot save the traces" in capsys.readouterr().err)


def test_a_symlinked_temp_folder_is_resolved_for_the_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "real").mkdir()
    try:
        (tmp_path / "link").symlink_to(tmp_path / "real")
    except OSError as err:
        pytest.skip(f"no symlinks on this computer: {err}")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "link"))
    with run.host_temp.host_temp(tmp_path / "out"):
        verify_equal(Path(os.environ["TMPDIR"]).parent, tmp_path / "real")
    verify_equal(list((tmp_path / "real").iterdir()), [])


def test_a_host_with_no_trace_leaves_nothing_and_unsets_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.delenv("TMPDIR", raising=False)
    with run.host_temp.host_temp(tmp_path / "out"):
        verify("TMPDIR" in os.environ)
    verify("TMPDIR" not in os.environ, "the variable was not removed again")
    verify_equal(list(tmp_path.iterdir()), [])


def test_a_child_process_puts_its_temp_files_in_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    script = "import tempfile; print(tempfile.gettempdir())"
    with run.host_temp.host_temp(tmp_path / "out"):
        done = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=60,
        )
        verify_equal(done.stdout.strip(), os.environ["TMPDIR"])


def test_a_folder_that_cannot_be_deleted_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    def refuse(_self: object) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(tempfile.TemporaryDirectory, "cleanup", refuse)
    with run.host_temp.host_temp(tmp_path / "out"):
        pass
    verify("FAILED: cannot delete" in capsys.readouterr().err)
