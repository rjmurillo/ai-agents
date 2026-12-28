"""The recheck command: which merges it reads, what it reports, and what it reopens."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from scripts.ci import post_merge_recheck as command
from scripts.recheck import report, tools
from scripts.recheck.check import Merge
from scripts.recheck.tools import OutsideError, RecheckError

NOW = datetime(2026, 12, 27, tzinfo=UTC)


def listed(number: int, *issues: int, bot: bool = False) -> dict[str, Any]:
    return {
        "number": number,
        "author": {"is_bot": bot},
        "mergeCommit": {"oid": f"{number:040x}"},
        "mergedAt": "2026-12-20T00:00:00Z",
        "closingIssuesReferences": [{"number": item} for item in issues],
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
    monkeypatch.setattr(command, "changed_files", lambda *_: ["a.py"])
    monkeypatch.setattr(command, "named_merges", lambda _: [Merge(9, "a" * 40, "t", (3,))])


class TestSample:
    def test_the_bots_are_out_and_the_order_is_the_hash(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rows = [listed(1), listed(2, bot=True), listed(3, 8), listed(4)]
        fake = FakeGh(json.dumps(rows))
        monkeypatch.setattr(command, "gh", fake)
        found = command.sampled_merges(14, 7, 0, NOW)
        assert {merge.pr for merge in found} == {1, 3, 4}
        assert command.sampled_merges(14, 7, 2, NOW) == found[:2]
        assert "merged:2026-12-13..2026-12-20" in fake.calls[0]

    def test_a_cut_list_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(command, "LISTED", 1)
        monkeypatch.setattr(command, "gh", FakeGh(json.dumps([listed(1)])))
        with pytest.raises(RecheckError, match="shorter"):
            command.sampled_merges(14, 7, 0, NOW)

    def test_a_named_pull_request_must_be_merged(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(command, "gh", FakeGh(json.dumps(listed(1) | {"mergeCommit": None})))
        with pytest.raises(RecheckError, match="did not merge"):
            command.named_merges([1])


class TestFailureReport:
    def test_it_reopens_each_closed_issue_with_the_evidence(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = FakeGh()
        monkeypatch.setattr(command, "gh", fake)
        assert command.report_failure(row("fail", 3, 4)) == ["#3", "#4"]
        reopened = [call for call in fake.writes() if call[1] == "reopen"]
        assert reopened == [("issue", "reopen", "3"), ("issue", "reopen", "4")]
        assert "it broke" in fake.bodies[0]

    def test_a_merge_without_an_issue_gets_the_comment_itself(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = FakeGh()
        monkeypatch.setattr(command, "gh", fake)
        assert command.report_failure(row("fail")) == ["#9"]
        assert fake.writes() == [("issue", "comment", "9")]

    def test_a_second_run_does_not_report_the_same_merge_again(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = FakeGh(json.dumps([{"body": report.evidence_comment(row("fail", 3))}]))
        monkeypatch.setattr(command, "gh", fake)
        assert command.report_failure(row("fail", 3)) == []
        assert fake.writes() == []

    def test_the_comment_holds_no_token_and_cannot_leave_its_block(self) -> None:
        token = "ghp_" + "a1B2" * 9
        text = report.evidence_comment(row("fail", 3, evidence=f"x {token}\n```\n@all"))
        assert token not in text
        assert text.count("```") == 2


class TestSummary:
    def test_the_rate_counts_only_judged_merges(self) -> None:
        rows = [row("pass"), row("pass"), row("fail"), row("uncovered"), row("pending")]
        text = report.summary(rows)
        assert "2 of 3 passed. Merges read: 5." in text
        assert "4 s per merge, 0 model tokens" in text

    def test_no_judged_merge_is_not_a_rate(self) -> None:
        assert "no merge got a verdict" in report.summary([row("uncovered")])
        assert "no merge got a verdict" in report.summary([])


@pytest.mark.usefixtures("quiet")
class TestCommand:
    @pytest.mark.parametrize(("verdict", "code"), [("pass", 0), ("fail", 1), ("uncovered", 0)])
    def test_exit_code_and_rows(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, verdict: str, code: int
    ) -> None:
        monkeypatch.setattr(command, "check_merge", lambda *_: row(verdict, 3))
        monkeypatch.setattr(command, "report_failure", lambda _: pytest.fail("not asked to"))
        out = tmp_path / "o.jsonl"
        assert command.main(["--pr", "9", "--out", str(out)]) == code
        assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == verdict

    def test_reopen_writes_where_it_reported(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(command, "check_merge", lambda *_: row("fail", 3))
        monkeypatch.setattr(command, "gh", FakeGh())
        out, page = tmp_path / "o.jsonl", tmp_path / "summary.md"
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        assert command.main(["--pr", "9", "--out", str(out), "--reopen"]) == 1
        assert json.loads(out.read_text(encoding="utf-8"))["reported_on"] == ["#3"]
        assert "0 of 1 passed" in page.read_text(encoding="utf-8")

    @pytest.mark.parametrize(("error", "code"), [(RecheckError("x"), 2), (OutsideError("x"), 3)])
    def test_an_error_is_not_a_verdict(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: Exception, code: int
    ) -> None:
        def refuse(*_: object) -> None:
            raise error

        monkeypatch.setattr(command, "check_merge", refuse)
        assert command.main(["--pr", "9", "--out", str(tmp_path / "o")]) == code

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
        ],
    )
    def test_a_wrong_choice_of_merges_is_a_usage_error(self, arguments: list[str]) -> None:
        with pytest.raises(SystemExit) as caught:
            command.main([*arguments, "--out", "o"])
        assert caught.value.code == 2


class TestParentCopy:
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
        line = "Path(sys.argv[sys.argv.index('--out') + 1]).write_text('{\"verdict\": \"fail\"}')"
        code = "import sys\nfrom pathlib import Path\n" + (line if writes else "")

        def clone(_repo: Path, _commit: str, target: Path) -> Path:
            script = target / "scripts/ci/post_merge_recheck.py"
            script.parent.mkdir(parents=True)
            script.write_text(code, encoding="utf-8")
            return target

        monkeypatch.setattr(command, "clone_at", clone)
        merge = Merge(9, "a" * 40, "t")
        if writes:
            assert command.check_with_parent(tmp_path, merge) == {"verdict": "fail"}
        else:
            with pytest.raises(RecheckError, match="gave no result"):
                command.check_with_parent(tmp_path, merge)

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
    def test_a_failed_command_is_an_outside_error(self, tmp_path: Path) -> None:
        with pytest.raises(OutsideError, match="failed"):
            tools.git(tmp_path, "rev-parse", "no-such-ref")

    def test_a_missing_command_is_an_outside_error(self) -> None:
        with pytest.raises(OutsideError, match="did not run"):
            tools.call("no-such-program-8520")
