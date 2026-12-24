"""Tests for the intake of one-shot cases (issue #8331)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "eval"))

import _oneshot_cases_intake as intake
import eval_oneshot_cases as cli

SHA = "a" * 40
SOURCE = "scripts/tool.py"


def thread(path: str, number: int, reply: str = "Fixed in abcdef1234.") -> dict[str, Any]:
    url = f"https://github.com/o/r/pull/1#discussion_r{number}"
    opening = {"author": {"login": "me"}, "body": "A real defect.", "url": url}
    answer = {"author": {"login": "me"}, "body": reply, "url": url + "0"}
    comments = [{**opening, "originalCommit": {"oid": SHA}}, answer]
    return {"path": path, "line": 1, "isResolved": True, "comments": comments}


def dump(*threads: dict[str, Any], number: int = 8000) -> dict[str, Any]:
    pr = {"number": number, "baseRefOid": SHA, "author": {"login": "me"}, "title": "t"}
    pr |= {"mergedAt": "2026-12-01T00:00:00Z", "reviewThreads": list(threads)}
    return {"mined_on": "2026-12-24", "pull_requests": [pr]}


def git(args: tuple[str, ...]) -> str | None:
    return {"rev-parse": SHA, "show": SOURCE, "merge-base": SHA}.get(args[0], "")


class TestAdmit:
    def test_an_accepted_finding_on_source_after_the_frozen_window_is_kept(self) -> None:
        rows, funnel = intake.admit(
            dump(thread(SOURCE, 1), thread("docs/a.md", 2)), sys.maxsize, git
        )
        assert [(r["id"], r["split"], r["merged"]) for r in rows] == [("R1", "heldout", True)]
        assert funnel == {"threads": 2, "accepted": 2, "on_source": 1, "admitted": 1}

    def test_a_pull_request_past_the_last_one_is_left_out(self) -> None:
        rows, funnel = intake.admit(dump(thread(SOURCE, 1)), 7999, git)
        assert (rows, funnel["threads"]) == ([], 0)

    def test_a_fix_that_git_cannot_find_is_counted_not_kept(self) -> None:
        rows, funnel = intake.admit(dump(thread(SOURCE, 1)), sys.maxsize, lambda _: None)
        assert (rows, funnel["fix_unresolved"]) == ([], 1)


def answer(*labels: dict[str, Any], text: str | None = None) -> str:
    said = json.dumps(list(labels)) if text is None else text
    return json.dumps({"type": "result", "result": said, "total_cost_usd": 0.5}) + "\n"


def admitted(*names: str) -> list[dict[str, Any]]:
    row: dict[str, Any] = {key: None for key in (*intake.FINDING_KEYS, *intake.TEXT_KEYS)}
    row |= {"merged": True, "first_reply": "Fixed.", "body": "private words", "path": SOURCE}
    return [{**row, "id": name, "url": f"u/{name}"} for name in names]


class TestLabels:
    def test_a_full_answer_is_read(self) -> None:
        out = answer({"id": "R1", "defect_class": "security"})
        labels, cost = intake.parse_labels(out, admitted("R1"))
        assert (labels, cost) == ([{"url": "u/R1", "defect_class": "security"}], 0.5)

    @pytest.mark.parametrize(
        "out",
        [
            "",
            "not json\n",
            answer(text="no list here"),
            answer({"id": "R2", "defect_class": "security"}),
            answer({"id": "R1", "defect_class": "invented"}),
        ],
    )
    def test_a_bad_answer_is_refused(self, out: str) -> None:
        with pytest.raises(ValueError):
            intake.parse_labels(out, admitted("R1"))

    def test_the_prompt_goes_through_stdin_and_the_model_gets_no_tools(self) -> None:
        seen: dict[str, Any] = {}

        def launch(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            seen.update(kwargs, argv=argv)
            out = answer({"id": "R1", "defect_class": "security"})
            return subprocess.CompletedProcess(argv, 0, out, "")

        intake.label_batch(admitted("R1"), "m", launch)
        assert "private words" in seen["input"]
        assert not any("private words" in part for part in seen["argv"])
        assert seen["argv"][seen["argv"].index("--tools") + 1] == ""

    def test_findings_hold_no_review_text(self) -> None:
        rows = intake.finding_rows(admitted("R1"), {"u/R1": {"defect_class": "security"}})
        assert "private words" not in json.dumps(rows)
        assert rows[0]["defect_class"] == "security"


class TestCli:
    def test_review_text_may_not_land_in_the_repository(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        source = tmp_path / "dump.json"
        source.write_text(json.dumps(dump()), encoding="utf-8")
        target = cli.REPO_ROOT / "evals" / "admitted.jsonl"
        code = cli.main(["admit", "--dump", str(source), "--out", str(target)])
        assert (code, target.exists()) == (cli.EXIT_CONFIG, False)
        assert "review text" in capsys.readouterr().err

    def test_admit_then_label_then_resume(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        files = {name: tmp_path / name for name in ("dump", "admitted", "labels", "findings")}
        files["dump"].write_text(json.dumps(dump(thread(SOURCE, 1))), encoding="utf-8")
        monkeypatch.setattr(cli, "git_run", git)
        argv = ["admit", "--dump", str(files["dump"]), "--out", str(files["admitted"])]
        assert cli.main(argv) == cli.EXIT_OK

        calls: list[int] = []

        def fake(batch: list[dict[str, Any]], _: str) -> tuple[list[dict[str, Any]], float]:
            calls.append(len(batch))
            if len(calls) == 1:
                raise ValueError("cut off")
            return [{"url": batch[0]["url"], "defect_class": "security"}], 0.25

        monkeypatch.setattr(intake, "label_batch", fake)
        argv = ["label", "--model", "m"]
        argv += [
            part
            for name in ("admitted", "labels", "findings")
            for part in (f"--{name}", str(files[name]))
        ]
        assert cli.main(argv) == cli.EXIT_NO_RESULT
        assert cli.main(argv) == cli.EXIT_OK
        assert cli.main(argv) == cli.EXIT_OK
        assert calls == [1, 1]
        assert cli.read_rows(files["findings"])[0]["defect_class"] == "security"
        assert json.loads(capsys.readouterr().out.splitlines()[-2])["cost_usd"] == 0.25
