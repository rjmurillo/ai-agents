"""The recheck command: which merges it reads, what it reports, and what it reopens."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from scripts.ci import post_merge_recheck as command
from scripts.recheck import definitions, merges, reopen, report, tools
from scripts.recheck.check import Merge
from scripts.recheck.tools import OutsideError, RecheckError

NOW = datetime(2026, 12, 27, tzinfo=UTC)


def reference(number: int, name: str = "r") -> dict[str, Any]:
    return {"number": number, "repository": {"name": name, "owner": {"login": "O"}}}


def listed(number: int, *issues: int, bot: bool = False) -> dict[str, Any]:
    return {
        "number": number,
        "author": {"is_bot": bot},
        "mergeCommit": {"oid": f"{number:040x}"},
        "mergedAt": "2026-12-20T00:00:00Z",
        "closingIssuesReferences": [reference(item) for item in issues],
    }


def row(verdict: str = "pass", *issues: int, evidence: str = "it broke") -> dict[str, Any]:
    checks = [{"id": "c", "condition": "a restart", "verdict": verdict, "evidence": evidence}]
    return {
        "pr": 9,
        "merge": "a" * 40,
        "issues": list(issues),
        "verdict": verdict,
        "checks": checks if verdict != "uncovered" else [],
        "definitions_from": "b" * 40,
        "seconds": 4.0,
    }


class FakeGh:
    """Record each ``gh`` call and answer the reads."""

    def __init__(self, answer: str = "[]") -> None:
        self.calls: list[tuple[str, ...]] = []
        self.answer = answer
        self.bodies: list[str] = []

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        if "--body-file" in args:
            self.bodies.append(Path(args[-1]).read_text(encoding="utf-8"))
        return self.answer

    def writes(self) -> list[tuple[str, ...]]:
        return [call[:3] for call in self.calls if call[0] == "issue"]


@pytest.fixture
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(command, "git", lambda *_: "x")
    monkeypatch.setattr(command, "refuse_installed_project", lambda: None)
    monkeypatch.setattr(command, "changed_files", lambda *_: ["a.py"])
    monkeypatch.setattr(command, "named_merges", lambda _: [Merge(9, "a" * 40, "t", (3,))])


class TestSample:
    @pytest.fixture(autouse=True)
    def home(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GH_REPO", "o/r")

    def test_an_issue_of_another_repository_is_not_ours(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        both = {"closingIssuesReferences": [reference(5, "other"), reference(6)]}
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps(listed(1) | both)))
        assert merges.named_merges([1])[0].issues == (6,)

    def test_the_repository_comes_from_gh_when_nothing_names_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("GH_REPO")
        monkeypatch.setattr(merges, "gh", FakeGh("o/r\n"))
        assert merges.repository() == "o/r"

    def test_the_bots_are_out_and_the_order_is_the_hash(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rows = [listed(1), listed(2, bot=True), listed(3, 8), listed(4)]
        fake = FakeGh(json.dumps(rows))
        monkeypatch.setattr(merges, "gh", fake)
        found = merges.sampled_merges(14, 7, 0, NOW)
        assert {merge.pr for merge in found} == {1, 3, 4}
        assert merges.sampled_merges(14, 7, 2, NOW) == found[:2]
        assert "merged:2026-12-13..2026-12-20" in fake.calls[0]

    def test_a_cut_list_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(merges, "LISTED", 1)
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps([listed(1)])))
        with pytest.raises(RecheckError, match="shorter"):
            merges.sampled_merges(14, 7, 0, NOW)

    def test_a_named_pull_request_must_be_merged(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(merges, "gh", FakeGh(json.dumps(listed(1) | {"mergeCommit": None})))
        with pytest.raises(RecheckError, match="did not merge"):
            merges.named_merges([1])


def comment(login: str, body: str) -> dict[str, Any]:
    return {"user": {"login": login}, "body": body}


class TestFailureReport:
    @staticmethod
    def answer(
        monkeypatch: pytest.MonkeyPatch, *issues: int, comments: Any = (), commit: str = "a" * 40
    ) -> FakeGh:
        fake = FakeGh(json.dumps([[], list(comments)]))
        monkeypatch.setattr(reopen, "gh", fake)
        monkeypatch.setattr(
            reopen, "named_merges", lambda numbers: [Merge(numbers[0], commit, "t", issues)]
        )
        return fake

    def test_it_reopens_each_closed_issue_with_the_evidence(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, 4)
        rows = [row("fail"), row("fixed-since"), row("needs-person")]
        assert reopen.report_rows(rows) == ["#3", "#4"]
        # The comment is the mark of a finished report, so it is the last write.
        assert [call[1:] for call in fake.writes()] == [
            *(("reopen", "3"), ("comment", "3")),
            *(("reopen", "4"), ("comment", "4")),
        ]
        assert "it broke" in fake.bodies[0]

    def test_the_issues_come_from_github_and_not_from_the_row(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        assert reopen.report_failure(row("fail", 77)) == ["#3"]

    def test_a_merge_without_an_issue_gets_the_comment_itself(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch)
        assert reopen.report_failure(row("fail")) == ["#9"]
        assert fake.writes() == [("issue", "comment", "9")]

    @pytest.mark.parametrize(
        ("login", "places"), [("github-actions[bot]", []), ("somebody", ["#3"])]
    )
    def test_only_its_own_earlier_report_stops_a_second_one(
        self, monkeypatch: pytest.MonkeyPatch, login: str, places: list[str]
    ) -> None:
        earlier = comment(login, report.evidence_comment(row("fail")))
        self.answer(monkeypatch, 3, comments=[comment("x", ""), earlier])
        assert reopen.report_failure(row("fail")) == places

    @pytest.mark.parametrize(
        "change",
        [{"pr": "9"}, {"merge": "main"}, {"definitions_from": None}, {"checks": [{"id": 1}]}],
    )
    def test_a_row_of_the_wrong_shape_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, change: dict[str, Any]
    ) -> None:
        fake = self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="not usable"):
            reopen.report_failure(row("fail") | change)
        assert fake.calls == []

    def test_one_bad_row_does_not_stop_the_next_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="reported on #3; .*not usable"):
            reopen.report_rows([row("fail") | {"pr": None}, row("fail")])

    def test_a_row_that_names_another_commit_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, commit="c" * 40)
        with pytest.raises(RecheckError, match="not as the row says"):
            reopen.report_failure(row("fail"))
        assert fake.calls == []

    def test_the_comment_shows_only_the_checks_that_failed(self) -> None:
        failed = row("fail")
        failed["checks"] += [{"id": "d", "condition": "x", "verdict": "pass", "evidence": "fine"}]
        assert "fine" not in report.evidence_comment(failed)

    def test_the_comment_holds_no_token_and_cannot_leave_its_block(self) -> None:
        token = "ghp_" + "a1B2" * 9
        text = report.evidence_comment(row("fail", 3, evidence=f"x {token}\n```\n@all"))
        assert token not in text
        assert text.count("```") == 2


class TestSummary:
    def test_the_rate_counts_only_judged_merges(self) -> None:
        out = ("uncovered", "pending", "needs-person", "broken-before", "error")
        rows = [row(item) for item in ("pass", "pass", "fail", "fixed-since", *out)]
        text = report.summary(rows)
        assert "2 of 4 passed. Merges read: 9." in text
        assert "4 s per merge, 0 model tokens" in text

    def test_a_result_for_a_person_comes_with_its_evidence(self) -> None:
        note = {"checks": [], "note": "gh did not answer"}
        text = report.summary([row("needs-person"), row("error") | note, row("pass")])
        questions = text.split("### Needs a look")[1]
        assert "c: it broke" in questions
        assert "gh did not answer" in questions
        assert "**#9** pass" not in questions
        assert "Needs a look" not in report.summary([row("pass")])

    def test_no_judged_merge_is_not_a_rate(self) -> None:
        assert "no merge got a verdict" in report.summary([row("uncovered")])
        assert "no merge got a verdict" in report.summary([])


@pytest.mark.usefixtures("quiet")
class TestCommand:
    @pytest.mark.parametrize(
        ("verdict", "code"), [("pass", 0), ("fail", 1), ("uncovered", 0), ("needs-person", 0)]
    )
    def test_exit_code_and_rows(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, verdict: str, code: int
    ) -> None:
        monkeypatch.setattr(command, "check_merge", lambda *_: row(verdict, 3))
        monkeypatch.setattr(command, "report_rows", lambda _: pytest.fail("not asked to"))
        out = tmp_path / "o.jsonl"
        assert command.main(["--pr", "9", "--out", str(out)]) == code
        assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == verdict

    def test_report_reads_the_rows_and_runs_no_check(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(command, "check_merge", lambda *_: pytest.fail("it ran a check"))
        monkeypatch.setattr(reopen, "report_failure", lambda found: [f"#{found['pr']}"])
        rows = tmp_path / "rows.jsonl"
        rows.write_text(f"{json.dumps(row('fail'))}\n{json.dumps(row())}\n", encoding="utf-8")
        assert command.main(["--report", str(rows)]) == 0
        assert capsys.readouterr().out == "reported on #9\n"

    @pytest.mark.parametrize("text", [None, "{", "3\n"])
    def test_report_refuses_a_file_it_cannot_read(self, tmp_path: Path, text: str | None) -> None:
        rows = tmp_path / "rows.jsonl"
        if text is not None:
            rows.write_text(text, encoding="utf-8")
        assert command.main(["--report", str(rows)]) == 2

    @pytest.mark.parametrize(
        ("error", "code"),
        [
            *((RecheckError("x"), 2), (KeyError("x"), 2), (TypeError("x"), 2)),
            *((OutsideError("x"), 3), (OSError("x"), 3)),
        ],
    )
    def test_an_error_on_one_merge_does_not_stop_the_next(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: Exception, code: int
    ) -> None:
        def answer(_repo: Path, merge: Merge, _tip: str) -> dict[str, Any]:
            if merge.pr == 1:
                raise error
            return row("fail")

        both = [Merge(number, "a" * 40, "t") for number in (1, 9)]
        monkeypatch.setattr(command, "named_merges", lambda _: both)
        monkeypatch.setattr(command, "check_merge", answer)
        out, page = tmp_path / "o.jsonl", tmp_path / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        assert command.main(["--pr", "1", "--out", str(out)]) == code
        found = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
        assert [item["verdict"] for item in found] == ["error", "fail"]
        assert "0 of 1 passed" in page.read_text(encoding="utf-8")

    def test_an_error_of_the_parent_s_copy_is_not_a_green_run(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(command, "check_one", lambda *_: row("error"))
        assert command.main(["--pr", "9", "--out", str(tmp_path / "o")]) == 2

    def test_a_merge_that_changes_the_recheck_goes_to_the_parent_s_copy(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(command, "changed_files", lambda *_: ["scripts/recheck/check.py"])
        monkeypatch.setattr(command, "check_merge", lambda *_: pytest.fail("the new copy ran"))
        monkeypatch.setattr(command, "check_with_parent", lambda *_: row("pass"))
        assert command.main(["--pr", "9", "--out", str(tmp_path / "o")]) == 0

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
    def test_a_wrong_choice_of_merges_is_a_usage_error(self, arguments: list[str]) -> None:
        with pytest.raises(SystemExit) as caught:
            command.main([*arguments, "--out", "o"])
        assert caught.value.code == 2

    def test_a_check_needs_a_place_for_its_rows(self) -> None:
        with pytest.raises(SystemExit) as caught:
            command.main(["--pr", "1"])
        assert caught.value.code == 2


class TestParentCopy:
    @pytest.fixture(autouse=True)
    def home(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GH_REPO", "o/r")

    @pytest.fixture
    def tree(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            target.mkdir()
            return target

        monkeypatch.setattr(command, "clone_at", clone)

    @pytest.mark.usefixtures("tree")
    def test_without_a_copy_on_the_parent_the_merge_is_uncovered(self, tmp_path: Path) -> None:
        found = command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"))
        assert found["verdict"] == "uncovered"
        assert "its parent has none" in found["note"]

    @pytest.mark.parametrize("writes", [True, False])
    def test_the_parent_s_copy_gives_the_row(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, writes: bool
    ) -> None:
        line = "Path(sys.argv[sys.argv.index('--out') + 1]).write_text('{\"verdict\": \"pass\"}')"
        code = "import sys\nfrom pathlib import Path\n" + (line if writes else "")

        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text(code, encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        merge = Merge(9, "a" * 40, "t")
        if writes:
            assert command.check_with_parent(tmp_path, merge) == {"verdict": "pass"}
        else:
            with pytest.raises(RecheckError, match="gave no result"):
                command.check_with_parent(tmp_path, merge)

    def test_the_parent_s_copy_gets_the_token_and_the_repository(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        code = (
            "import json, os, sys\nfrom pathlib import Path\n"
            "names = [os.environ.get(name) for name in ('GH_TOKEN', 'GH_REPO')]\n"
            "out = Path(sys.argv[sys.argv.index('--out') + 1])\n"
            "out.write_text(json.dumps({'verdict': 'pass', 'names': names}))\n"
        )

        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text(code, encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        monkeypatch.setenv("GH_TOKEN", "stand-in")
        found = command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"))
        assert found["names"] == ["stand-in", "o/r"]

    def test_a_parent_s_copy_that_hangs_is_an_error(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text("import time; time.sleep(9)", encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        monkeypatch.setattr(command, "PARENT_TIMEOUT_SECONDS", 0.3)
        with pytest.raises(RecheckError, match="took too long"):
            command.check_with_parent(tmp_path, Merge(9, "a" * 40, "t"))


class TestTools:
    def test_a_token_at_the_cut_does_not_reach_an_error(self) -> None:
        token = "ghp_" + "a1B2" * 9
        text = tools.tail(f"{token} " + "x" * (tools.ERROR_CHARS - 10))
        assert token[-9:] not in text
        assert len(text) <= tools.ERROR_CHARS

    def test_a_failed_command_is_an_outside_error(self, tmp_path: Path) -> None:
        with pytest.raises(OutsideError, match="failed"):
            tools.git(tmp_path, "rev-parse", "no-such-ref")

    def test_a_missing_command_is_an_outside_error(self) -> None:
        with pytest.raises(OutsideError, match="did not run"):
            tools.call("no-such-program-8520")


@pytest.mark.skipif(os.name == "nt", reason="the stand-in for gh is a script with a shebang")
class TestParentCopyForReal:
    """A merge breaks a command, softens its check, and breaks the recheck, all in one."""

    GOOD, BAD = "print('good')\n", "print('bad')\n"
    #: The Python of the test run can have the project installed. That refusal has its own test.
    NO_REFUSAL = "\n\ndef refuse_installed_project() -> None:\n    return\n"
    COPIED = ("check", "definitions", "merges", "reopen", "report", "steps", "tools", "__init__")

    def commit(self, tree: Path, files: dict[str, str]) -> str:
        def git(*args: str) -> str:
            who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
            return subprocess.run(
                ["git", "-C", str(tree), *who, "-c", "commit.gpgsign=false", *args],
                check=True,
                capture_output=True,
                encoding="utf-8",
            ).stdout.strip()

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
        names += ["scripts/ci/post_merge_recheck.py"]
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

        found = command.check_with_parent(tree, Merge(9, merge, "t", (3,)))
        assert found["definitions_from"] == before
        assert [check["verdict"] for check in found["checks"]] == ["fail"]
        assert "stdout lacks 'good'" in found["checks"][0]["evidence"]
        assert (found["verdict"], found["issues"]) == ("needs-person", [3])
        assert "also changed the recheck" in found["note"]
