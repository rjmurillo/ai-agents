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
from scripts.recheck import definitions, report, steps, tools
from scripts.recheck.check import Merge, check_merge
from tests.lib.expectations import expect, expect_equal
from tests.recheck.small_repo import LOSSY, RESTART, Repo, judged, suite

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


class TestText:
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


class TestDefinitionsFrom:
    @staticmethod
    def test_the_old_check_runs_against_main_as_it_is(repo: Repo) -> None:
        merge = repo.commit({"app/job.py": LOSSY})
        softer: RawDefinition = RESTART | {"steps": [{"name": "a", "run": ["{python}", "-V"]}]}
        repo.commit(suite(softer))
        now = judged(repo, merge)
        expect_equal([check["verdict"] for check in now["checks"]], ["pass", "needs-person"])
        order = f"--definitions-from {merge[:12]}"
        expect(order in now["checks"][1]["evidence"], repr(now["checks"][1]))
        tip = repo.git("rev-parse", "HEAD")
        old = check_merge(repo.path, Merge(7, merge, "2026-12-20T00:00:00Z"), tip, merge)
        expect_equal([check["verdict"] for check in old["checks"]], ["fail"])

    @staticmethod
    def test_the_command_passes_the_commit_on(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, repo: Repo
    ) -> None:
        asked: list[str] = []

        def answer(_repo: Path, merge: Merge, tip: str, source: str) -> Row:
            asked.extend((tip, source))
            return command.empty_row(merge, "uncovered", "")

        first, last = repo.git("rev-parse", "HEAD"), repo.commit({"b": "1"})
        monkeypatch.setattr(command, "refuse_installed_project", lambda: None)
        monkeypatch.setattr(command, "named_merges", lambda _: [Merge(9, last, "t")])
        monkeypatch.setattr(command, "check_merge", answer)
        places = ["--repo-root", str(repo.path), "--out", str(tmp_path / "o")]
        commits = ["--tip", "HEAD", "--definitions-from", "HEAD^1"]
        expect_equal(command.main(["--pr", "9", *places, *commits]), 0)
        expect_equal(asked, [last, first])


def test_a_failed_row_of_the_parent_s_copy_keeps_its_note(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    merge = Merge(9, "a" * 40, "t")
    failed = command.empty_row(merge, "fail", "stopped: x")

    def write(arguments: list[str], **_: str) -> tools.Done:
        out = Path(arguments[arguments.index("--out") + 1])
        out.write_text(json.dumps(failed), encoding="utf-8")
        return tools.Done(0, "", "")

    def clone(_repo: Path, _commit: str, target: Path) -> Path:
        script = target / "scripts/ci/post_merge_recheck.py"
        script.parent.mkdir(parents=True)
        script.touch()
        return target

    monkeypatch.setenv("GH_REPO", "o/r")
    monkeypatch.setattr(command, "clone_at", clone)
    monkeypatch.setattr(command, "run_process", write)
    found = command.check_with_parent(tmp_path, merge, "HEAD")
    expect_equal(found["verdict"], "needs-person")
    expect(found["note"].startswith("stopped: x; the merge also changed"), repr(found["note"]))
