"""The limits of a process that the recheck starts, and of the text that it keeps."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.ci import post_merge_recheck as command
from scripts.recheck import definitions, reopen, report, steps, tools
from scripts.recheck.check import Merge
from tests.lib.expectations import expect, expect_equal
from tests.recheck.fake_gh import row
from tests.recheck.small_repo import RESTART, Repo

if TYPE_CHECKING:
    from scripts.recheck.rows import RawDefinition, Row

TOKEN = "ghp_" + "a1B2" * 9


def run(code: str, *, stdin: str = "", timeout: int = 20) -> tools.Done:
    return tools.run_process(
        [sys.executable, "-c", code], env=os.environ, stdin=stdin, timeout=timeout
    )


class TestProcess:
    @staticmethod
    def test_a_process_gets_its_input_and_gives_both_outputs() -> None:
        code = "import sys; print(sys.stdin.read()); print('e', file=sys.stderr); sys.exit(3)"
        expect_equal(run(code, stdin="caf\u00e9"), tools.Done(3, "caf\u00e9\n", "e\n"))

    @staticmethod
    @pytest.mark.parametrize("stream", ["stdout", "stderr"])
    def test_a_process_that_prints_without_end_is_stopped(
        monkeypatch: pytest.MonkeyPatch, stream: str
    ) -> None:
        monkeypatch.setattr(tools, "OUTPUT_BYTES", 100_000)
        code = f"import sys\nwhile True: sys.{stream}.write('x' * 1000)"
        with pytest.raises(TimeoutError, match="more than 100000 bytes of output"):
            run(code)

    @staticmethod
    def test_a_quick_process_that_prints_too_much_is_refused(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(tools, "OUTPUT_BYTES", 10)
        with pytest.raises(TimeoutError, match="more than 10 bytes"):
            run("print('x' * 10)")

    @staticmethod
    def test_a_process_that_hangs_is_stopped() -> None:
        with pytest.raises(TimeoutError, match="no result after 1 s"):
            run("import time; time.sleep(30)", timeout=1)

    @staticmethod
    @pytest.mark.skipif(os.name == "nt", reason="Windows has no process groups")
    def test_a_child_does_not_outlive_its_step(tmp_path: Path) -> None:
        mark = tmp_path / "mark"
        child = f"import time; time.sleep(1); open({os.fspath(mark)!r}, 'w').close()"
        run(f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {child!r}])")
        time.sleep(1.5)
        expect(not mark.exists(), "the child must end with the step")

    @staticmethod
    def test_a_step_that_prints_too_much_has_a_problem(
        monkeypatch: pytest.MonkeyPatch, repo: Repo
    ) -> None:
        monkeypatch.setattr(tools, "OUTPUT_BYTES", 50_000)
        row: RawDefinition = RESTART | {
            "steps": [{"name": "a", "run": ["{python}", "-c", "print('x' * 60_000)"]}]
        }
        found = steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])
        expect_equal(
            [item.problems for item in found], [("stopped after more than 50000 bytes of output",)]
        )

    @staticmethod
    @pytest.mark.parametrize(("program", "count"), [("gh", 2), ("git", 0)])
    def test_only_gh_gets_the_token(
        monkeypatch: pytest.MonkeyPatch, program: str, count: int
    ) -> None:
        given: list[str] = []

        def note(_: tuple[str, ...], *, env: dict[str, str]) -> tools.Done:
            given.extend(env)
            return tools.Done(0, "", "")

        for name in tools.TOKENS:
            monkeypatch.setenv(name, "stand-in")
        monkeypatch.setattr(tools, "run_process", note)
        tools.call(program, "x")
        expect_equal(len(set(given) & set(tools.TOKENS)), count)
        expect("PATH" in given, "the program needs the rest of the environment")

    @staticmethod
    def test_a_full_disk_is_not_a_failed_recheck(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def full(_: list[Row]) -> str:
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(command, "refuse_installed_project", lambda: None)
        monkeypatch.setattr(command, "named_merges", lambda _: [])
        monkeypatch.setattr(command, "summary", full)
        out = ["--out", str(tmp_path / "o"), "--tip", "HEAD"]
        expect_equal(command.main(["--pr", "9", *out]), command.EXIT_EXTERNAL)


class TestText:
    @staticmethod
    def test_a_text_that_grows_stays_under_the_limit() -> None:
        shown = report.fenced("\n" * 3 + "a" + "\n" * 3000 + "::x\n" * 200)
        expect(len(shown[1]) <= report.EVIDENCE_CHARS, repr(len(shown[1])))
        expect("\n::" not in shown[1], "no line may start with an order")

    @staticmethod
    def test_a_long_word_does_not_keep_the_redactor_busy() -> None:
        text, limit = "a-" * 1_000_000, 5
        started = time.monotonic()
        tools.tail(text)
        tools.head(text, 100)
        report.fenced(text)
        expect(time.monotonic() - started < limit, "the text must be cut before the redaction")

    @staticmethod
    def test_a_token_at_the_first_cut_is_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(tools, "REDACT_CHARS", 60)
        fill = "x " * 20
        expect_equal(tools.tail(TOKEN + " " + fill), fill.strip())
        expect_equal(tools.head(fill + TOKEN, 100), fill.strip())


def from_parent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, given: Row) -> Row:
    def write(arguments: list[str], **_: str) -> tools.Done:
        out = Path(arguments[arguments.index("--out") + 1])
        out.write_text(json.dumps(given), encoding="utf-8")
        return tools.Done(0, "", "")

    def clone(_repo: Path, _commit: str, target: Path) -> Path:
        script = target / "scripts/ci/post_merge_recheck.py"
        script.parent.mkdir(parents=True)
        script.touch()
        return target

    monkeypatch.setenv("GH_REPO", "o/r")
    monkeypatch.setattr(command, "clone_at", clone)
    monkeypatch.setattr(command, "run_process", write)
    return command.check_with_parent(tmp_path, Merge(given["pr"], given["merge"], "t"), "HEAD")


def test_a_failed_row_of_the_parent_s_copy_keeps_its_note(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failed = command.empty_row(Merge(9, "a" * 40, "t"), "fail", "stopped: x")
    found = from_parent(monkeypatch, tmp_path, failed)
    expect_equal(found["verdict"], "needs-person")
    expect(found["note"].startswith("stopped: x; the merge also changed"), repr(found["note"]))


def test_an_older_copy_does_not_name_a_scheduled_run_a_pass(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    old = row("pass")
    expect_equal(from_parent(monkeypatch, tmp_path, old)["verdict"], "pass")
    del old["checks"][0]["steps"]
    expect_equal(from_parent(monkeypatch, tmp_path, old)["verdict"], "scheduled-run-only")


@pytest.mark.parametrize("cut", [b'{"pr": 1', b'{"note": "\xc3'])
def test_a_row_that_was_cut_does_not_hide_the_whole_ones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cut: bytes
) -> None:
    path = tmp_path / "rows.jsonl"
    path.write_bytes(json.dumps(row("fail")).encode("utf-8") + b"\n" + cut)
    expect_equal(reopen.read_rows(path), [row("fail")])
    expect("the last row was cut" in capsys.readouterr().err, "no note about the cut row")


def test_a_whole_last_row_counts_without_a_line_break(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    path.write_text(json.dumps(row("fail")), encoding="utf-8")
    expect_equal(reopen.read_rows(path), [row("fail")])


def test_a_broken_line_before_the_end_is_not_readable(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    path.write_text('{"pr": 1\n' + json.dumps(row("fail")) + "\n", encoding="utf-8")
    with pytest.raises(tools.RecheckError, match="not readable"):
        reopen.read_rows(path)
