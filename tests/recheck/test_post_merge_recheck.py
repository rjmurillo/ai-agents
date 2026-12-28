"""The recheck command: which merges it reads, what it reports, and what it reopens."""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.ci import post_merge_recheck as command
from scripts.recheck import definitions, merges, reopen, tools
from scripts.recheck.check import Merge
from scripts.recheck.tools import LoginError, OutsideError, RecheckError
from tests.lib.expectations import expect, expect_equal
from tests.recheck.fake_gh import FakeGh, row

if TYPE_CHECKING:
    from scripts.recheck.rows import Json, Row

NOW = datetime(2026, 12, 27, tzinfo=UTC)


def reference(number: int, name: str = "r") -> dict[str, Json]:
    return {"number": number, "repository": {"name": name, "owner": {"login": "O"}}}


def listed(number: int, *issues: int, bot: bool | None = False) -> dict[str, Json]:
    return {
        "number": number,
        "author": None if bot is None else {"is_bot": bot},
        "mergeCommit": {"oid": f"{number:040x}"},
        "mergedAt": "2026-12-20T00:00:00Z",
        "closingIssuesReferences": [reference(item) for item in issues],
    }


@pytest.fixture
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(command, "git", lambda *_: "x")
    monkeypatch.setattr(command, "refuse_installed_project", lambda: None)
    monkeypatch.setattr(command, "changed_files", lambda *_: ["a.py"])
    monkeypatch.setattr(command, "named_merges", lambda _: [Merge(9, "a" * 40, "t", (3,))])


class TestSample:
    @pytest.fixture(autouse=True)
    @staticmethod
    def home(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GH_REPO", "o/r")

    @staticmethod
    def test_an_issue_of_another_repository_is_not_ours(monkeypatch: pytest.MonkeyPatch) -> None:
        both = {"closingIssuesReferences": [reference(5, "other"), reference(6)]}
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps(listed(1) | both)))
        expect_equal(merges.named_merges([1])[0].issues, (6,))

    @staticmethod
    def test_the_repository_comes_from_gh_when_nothing_names_it(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("GH_REPO")
        monkeypatch.setattr(merges, "gh", FakeGh("o/r\n"))
        expect_equal(merges.repository(), "o/r")

    @staticmethod
    def test_the_bots_are_out_and_the_order_is_the_hash(monkeypatch: pytest.MonkeyPatch) -> None:
        rows = [listed(1), listed(2, bot=True), listed(3, 8), listed(4, bot=None)]
        fake = FakeGh(json.dumps(rows))
        monkeypatch.setattr(merges, "gh", fake)
        found = merges.sampled_merges(14, 7, 0, NOW)
        expect_equal({merge.pr for merge in found}, {1, 3, 4})
        expect_equal(merges.sampled_merges(14, 7, 2, NOW), found[:2])
        expect("merged:2026-12-13..2026-12-19" in fake.calls[0], repr(fake.calls[0]))

    @staticmethod
    def test_windows_that_touch_share_no_day(monkeypatch: pytest.MonkeyPatch) -> None:
        fake = FakeGh()
        monkeypatch.setattr(merges, "gh", fake)
        for since, until in ((14, 7), (7, 0)):
            merges.sampled_merges(since, until, 0, NOW)
        windows = [next(item for item in call if "merged:" in item) for call in fake.calls]
        expect_equal(windows, ["merged:2026-12-13..2026-12-19", "merged:2026-12-20..2026-12-27"])

    @staticmethod
    def test_a_cut_list_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(merges, "LISTED", 1)
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps([listed(1)])))
        with pytest.raises(RecheckError, match="shorter"):
            merges.sampled_merges(14, 7, 0, NOW)

    @staticmethod
    def test_a_named_pull_request_must_be_merged(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps(listed(1) | {"mergeCommit": None})))
        with pytest.raises(RecheckError, match="did not merge"):
            merges.named_merges([1])

    @staticmethod
    def test_a_merge_without_a_commit_does_not_leave_the_sample_unseen(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        rows = [listed(1), listed(2) | {"mergeCommit": None}]
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps(rows)))
        with pytest.raises(RecheckError, match=r"no merge commit for \[2\]"):
            merges.sampled_merges(14, 7, 0, NOW)


@pytest.mark.usefixtures("quiet")
class TestCommand:
    @staticmethod
    @pytest.mark.parametrize(
        ("verdict", "code"), [("pass", 0), ("fail", 1), ("uncovered", 0), ("needs-person", 0)]
    )
    def test_exit_code_and_rows(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, verdict: str, code: int
    ) -> None:
        monkeypatch.setattr(command, "check_merge", lambda *_: row(verdict, 3))
        monkeypatch.setattr(command, "report_rows", lambda _: pytest.fail("not asked to"))
        out = tmp_path / "o.jsonl"
        expect_equal(command.main(["--pr", "9", "--out", str(out)]), code)
        expect_equal(json.loads(out.read_text(encoding="utf-8"))["verdict"], verdict)

    @staticmethod
    def test_report_reads_the_rows_and_runs_no_check(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(command, "check_merge", lambda *_: pytest.fail("it ran a check"))
        monkeypatch.setattr(
            reopen, "report_failure", lambda found, places: places.append(f"#{found['pr']}")
        )
        rows = tmp_path / "rows.jsonl"
        rows.write_text(f"{json.dumps(row('fail'))}\n{json.dumps(row())}\n", encoding="utf-8")
        expect_equal(command.main(["--report", str(rows)]), 0)
        expect_equal(capsys.readouterr().out, "reported on #9\n")

    @staticmethod
    @pytest.mark.parametrize("text", [None, "{", "3\n"])
    def test_report_refuses_a_file_it_cannot_read(tmp_path: Path, text: str | None) -> None:
        rows = tmp_path / "rows.jsonl"
        if text is not None:
            rows.write_text(text, encoding="utf-8")
        expect_equal(command.main(["--report", str(rows)]), 2)

    @staticmethod
    @pytest.mark.parametrize(
        ("error", "code"),
        [
            *(
                (RecheckError("x"), 2),
                (KeyError("x"), 2),
                (TypeError("x"), 2),
                (AttributeError("x"), 2),
            ),
            *((OutsideError("x"), 3), (OSError("x"), 3), (LoginError("x"), 4)),
        ],
    )
    def test_an_error_on_one_merge_does_not_stop_the_next(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: Exception, code: int
    ) -> None:
        def answer(_repo: Path, merge: Merge, _tip: str) -> Row:
            if merge.pr == 1:
                raise error
            return row("fail")

        both = [Merge(number, "a" * 40, "t") for number in (1, 9)]
        monkeypatch.setattr(command, "named_merges", lambda _: both)
        monkeypatch.setattr(command, "check_merge", answer)
        out, page = tmp_path / "o.jsonl", tmp_path / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        expect_equal(command.main(["--pr", "1", "--out", str(out)]), code)
        found = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
        expect_equal([item["verdict"] for item in found], ["error", "fail"])
        expect(
            "0 of 1 passed" in page.read_text(encoding="utf-8"),
            "the page must show the count of passed merges",
        )

    @staticmethod
    def test_a_merge_that_ends_in_an_error_keeps_its_time(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        nap = 0.2

        def slow(*_: Path | Merge | str) -> Row:
            time.sleep(nap)
            message = "x"
            raise RecheckError(message)

        monkeypatch.setattr(command, "check_merge", slow)
        out = tmp_path / "o.jsonl"
        command.main(["--pr", "9", "--out", str(out)])
        seconds = json.loads(out.read_text(encoding="utf-8"))["seconds"]
        expect(seconds >= nap, repr(seconds))

    @staticmethod
    def test_a_place_that_cannot_hold_the_rows_is_not_a_failed_recheck(tmp_path: Path) -> None:
        out = str(tmp_path / "missing/o.jsonl")
        expect(
            command.main(["--pr", "9", "--out", out]) == command.EXIT_CONFIG,
            "exit 1 is for a failed recheck only",
        )

    @staticmethod
    def test_a_printed_error_gives_the_runner_no_order(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        error = RecheckError("a\n::error::x ##[group]y")

        def refuse(_: Path) -> list[Row]:
            raise error

        monkeypatch.setattr(command, "read_rows", refuse)
        expect_equal(command.main(["--report", str(tmp_path / "rows.jsonl")]), 2)
        expect_equal(capsys.readouterr().err, "error: a\n> ::error::x ## [group]y\n")

    @staticmethod
    def test_the_note_of_an_error_holds_no_token(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GH_TOKEN", "odd.token-shape_8520")
        note = command.empty_row(Merge(1, "a" * 40, "t"), "error", "x odd.token-shape_8520")["note"]
        expect("odd.token-shape_8520" not in note, repr(note))

    @staticmethod
    def test_an_error_of_the_parent_s_copy_is_not_a_green_run(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(command, "check_one", lambda *_: row("error"))
        out = str(tmp_path / "o")
        expect(
            command.main(["--pr", "9", "--out", out]) == command.EXIT_CONFIG,
            "an error must end with exit 2",
        )

    @staticmethod
    def test_a_merge_that_changes_the_recheck_goes_to_the_parent_s_copy(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(command, "changed_files", lambda *_: ["scripts/recheck/check.py"])
        monkeypatch.setattr(command, "check_merge", lambda *_: pytest.fail("the new copy ran"))
        tips: list[str] = []

        def parent(_repo: Path, _merge: Merge, tip: str) -> Row:
            tips.append(tip)
            return row("pass")

        monkeypatch.setattr(command, "check_with_parent", parent)
        monkeypatch.setattr(command, "git", lambda *_: "c" * 40 + "\n")
        expect_equal(command.main(["--pr", "9", "--out", str(tmp_path / "o")]), 0)
        expect_equal(tips, ["c" * 40])

    @staticmethod
    @pytest.mark.parametrize(
        "arguments",
        [
            [],
            ["--pr", "1", "--since-days", "2"],
            ["--since-days", "2", "--until-days", "2"],
            ["--since-days", "2", "--sample", "-1"],
            ["--pr", "1", "--report", "rows"],
        ],
    )
    def test_a_wrong_choice_of_merges_is_a_usage_error(arguments: list[str]) -> None:
        with pytest.raises(SystemExit) as caught:
            command.main([*arguments, "--out", "o"])
        expect_equal(caught.value.code, 2)

    @staticmethod
    def test_a_check_needs_a_place_for_its_rows() -> None:
        with pytest.raises(SystemExit) as caught:
            command.main(["--pr", "1"])
        expect_equal(caught.value.code, 2)


class TestParentCopy:
    @pytest.fixture(autouse=True)
    @staticmethod
    def home(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GH_REPO", "o/r")

    @pytest.fixture
    @staticmethod
    def tree(monkeypatch: pytest.MonkeyPatch) -> None:
        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            target.mkdir()
            return target

        monkeypatch.setattr(command, "clone_at", clone)

    @staticmethod
    @pytest.mark.usefixtures("tree")
    def test_without_a_copy_on_the_parent_the_merge_is_uncovered(tmp_path: Path) -> None:
        found = command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"), "HEAD")
        expect_equal(found["verdict"], "uncovered")
        expect("its parent has none" in found["note"], repr(found["note"]))

    @staticmethod
    @pytest.mark.parametrize("writes", [True, False])
    def test_the_parent_s_copy_gives_the_row(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, writes: bool
    ) -> None:
        line = f"Path(sys.argv[sys.argv.index('--out') + 1]).write_text({json.dumps(row())!r})"
        code = "import sys\nfrom pathlib import Path\n" + (line if writes else "")

        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text(code, encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        merge = Merge(9, "a" * 40, "t")
        if writes:
            expect_equal(command.check_with_parent(tmp_path, merge, "HEAD"), row())
        else:
            with pytest.raises(RecheckError, match="gave no result"):
                command.check_with_parent(tmp_path, merge, "HEAD")

    @staticmethod
    def test_the_parent_s_copy_gets_the_token_the_repository_and_the_tip(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        code = (
            "import json, os, sys\nfrom pathlib import Path\n"
            "names = [os.environ.get(name) for name in ('GH_TOKEN', 'GITHUB_TOKEN', 'GH_REPO')]\n"
            "names.append(sys.argv[sys.argv.index('--tip') + 1])\n"
            "out = Path(sys.argv[sys.argv.index('--out') + 1])\n"
            f"row = json.loads({json.dumps(row())!r})\n"
            "out.write_text(json.dumps(row | {'note': ' '.join(names)}))\n"
        )

        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text(code, encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        monkeypatch.setenv("GH_TOKEN", "stand-in")
        monkeypatch.setenv("GITHUB_TOKEN", "second")
        found = command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"), "HEAD")
        expect_equal(found["note"], "stand-in second o/r HEAD")

    @staticmethod
    @pytest.mark.usefixtures("tree")
    @pytest.mark.parametrize(
        "change", [{"pr": 8}, {"merge": "b"}, {"seconds": None}, {"verdict": 1}, {"checks": [1]}]
    )
    def test_a_row_of_another_merge_or_shape_is_an_error(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: dict[str, Json]
    ) -> None:
        found = {name: value for name, value in {**row(), **change}.items() if value is not None}

        def write(arguments: list[str], **_: str) -> tools.Done:
            out = Path(arguments[arguments.index("--out") + 1])
            out.write_text(json.dumps(found), encoding="utf-8")
            return tools.Done(0, "", "")

        monkeypatch.setattr(Path, "is_file", lambda _: True)
        monkeypatch.setattr(command, "run_process", write)
        with pytest.raises(RecheckError, match="no usable row"):
            command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"), "HEAD")

    @staticmethod
    def test_a_parent_s_copy_that_hangs_is_an_error(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text("import time; time.sleep(9)", encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        monkeypatch.setattr(command, "PARENT_TIMEOUT_SECONDS", 0.3)
        with pytest.raises(RecheckError, match="took too long"):
            command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"), "HEAD")


class TestTools:
    @staticmethod
    @pytest.mark.parametrize("name", ["GH_TOKEN", "GITHUB_TOKEN"])
    def test_the_token_of_this_process_goes_whatever_its_shape(
        monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        monkeypatch.setenv(name, "odd.token-shape_8520")
        expect(
            "odd.token-shape_8520" not in tools.redacted("x odd.token-shape_8520 y"),
            "the odd token must not stay in the text",
        )

    @staticmethod
    def test_a_token_at_the_cut_does_not_reach_an_error() -> None:
        token = "ghp_" + "a1B2" * 9
        text = tools.tail(f"{token} " + "x" * (tools.ERROR_CHARS - 10))
        expect(token[-9:] not in text, repr(text))
        expect(len(text) <= tools.ERROR_CHARS, "the error text must fit the limit")

    @staticmethod
    def test_a_failed_command_is_an_outside_error(tmp_path: Path) -> None:
        with pytest.raises(OutsideError, match="failed"):
            tools.git(tmp_path, "rev-parse", "no-such-ref")

    @staticmethod
    def test_a_missing_command_is_an_outside_error() -> None:
        with pytest.raises(OutsideError, match="did not run"):
            tools.call("no-such-program-8520")

    @staticmethod
    def test_a_command_that_hangs_is_an_outside_error(monkeypatch: pytest.MonkeyPatch) -> None:
        def hang(*_: str, **__: str) -> tools.Done:
            message = "no result after 1 s"
            raise TimeoutError(message)

        monkeypatch.setattr(tools, "run_process", hang)
        with pytest.raises(OutsideError, match="no result after 1 s"):
            tools.call("gh")

    @staticmethod
    def test_output_that_is_not_text_does_not_stop_the_recheck() -> None:
        shown = tools.call(sys.executable, "-c", r"import os; os.write(1, b'\xff ok')")
        expect_equal(shown, "\ufffd ok")


@pytest.mark.skipif(os.name == "nt", reason="the stand-in for gh is a script with a shebang")
class TestParentCopyForReal:
    """A merge breaks a command, softens its check, and breaks the recheck, all in one."""

    GOOD, BAD = "print('good')\n", "print('bad')\n"
    #: The Python of the test run can have the project installed. That refusal has its own test.
    NO_REFUSAL = "\n\ndef refuse_installed_project() -> None:\n    return\n"
    COPIED = (
        "check",
        "definitions",
        "merges",
        "reopen",
        "report",
        "rows",
        "steps",
        "tools",
        "__init__",
    )

    @staticmethod
    def commit(tree: Path, files: dict[str, str]) -> str:
        def git(*args: str) -> str:
            who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
            return tools.git(tree, *who, "-c", "commit.gpgsign=false", *args).strip()

        for name, text in files.items():
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            (tree / name).write_text(text, encoding="utf-8")
        if not (tree / ".git").is_dir():
            git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "c")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        return git("rev-parse", "HEAD")

    @staticmethod
    def suite(wanted: str) -> dict[str, str]:
        step = {"name": "s", "run": ["{python}", "app.py"], "expect": {"stdout_has": [wanted]}}
        only = {"id": "app", "kind": "steps", "condition": "cold", "touches": ["app.py"]}
        return {definitions.DEFINITIONS: json.dumps({"definitions": [only | {"steps": [step]}]})}

    def test_the_copy_on_the_parent_judges_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        names = [f"scripts/recheck/{name}.py" for name in self.COPIED]
        names += ["scripts/__init__.py", "scripts/redact_secrets.py"]
        names += ["scripts/ci/post_merge_recheck.py", "scripts/ci/merge_tree_materialization.py"]
        names += ["scripts/cli_exec.py"]
        texts = {name: (command.REPO_ROOT / name).read_text(encoding="utf-8") for name in names}
        texts["scripts/recheck/steps.py"] += self.NO_REFUSAL
        tree = tmp_path / "repo"
        before = self.commit(tree, texts | self.suite("good") | {"app.py": self.GOOD})
        broken = {"scripts/recheck/check.py": "raise SystemExit(9)\n", "app.py": self.BAD}
        merge = self.commit(tree, broken | self.suite("bad"))

        shown = listed(9, 3) | {"mergeCommit": {"oid": merge}}
        gh = tmp_path / "bin/gh"
        gh.parent.mkdir()
        gh.write_text(f"#!/bin/sh\ncat <<'END'\n{json.dumps(shown)}\nEND\n", encoding="utf-8")
        gh.chmod(0o755)
        monkeypatch.setenv("PATH", f"{gh.parent}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv("GH_REPO", "o/r")

        found = command.check_with_parent(tree, Merge(9, merge, "t", (3,)), merge)
        expect_equal(found["definitions_from"], before)
        expect_equal([check["verdict"] for check in found["checks"]], ["fail"])
        expect(
            "stdout lacks 'good'" in found["checks"][0]["evidence"],
            repr(found["checks"][0]["evidence"]),
        )
        expect_equal((found["verdict"], found["issues"]), ("needs-person", [3]))
        expect("also changed the recheck" in found["note"], repr(found["note"]))
