"""Tests for the review-feedback corpus builder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.eval._review_feedback_corpus_test_support import (
    FIX,
    MB,
    URL_PREFIX,
    accepted_thread,
    admitted_row,
    comment,
    pull,
    thread,
    write_jsonl,
)
from tests.eval._review_feedback_corpus_test_support import (
    mod as mod,
)


class TestFindingRows:
    def test_keys_equal_finding_keys_in_order(self, mod: Any) -> None:
        rows = mod.finding_rows([admitted_row(7000, "R1")], {})

        assert list(rows[0]) == list(mod.FINDING_KEYS)

    def test_finding_keys_end_with_the_label_keys(self, mod: Any) -> None:
        assert tuple(mod.FINDING_KEYS[-len(mod.LABEL_KEYS) :]) == tuple(mod.LABEL_KEYS)
        assert mod.LABEL_KEYS[-2:] == ("lesson", "pattern")

    def test_working_columns_are_dropped(self, mod: Any) -> None:
        rows = mod.finding_rows([admitted_row(7000, "R1")], {})

        for dropped in ("title", "body", "first_reply", "disposition", "diff_chars_all"):
            assert dropped not in rows[0]

    def test_rows_sort_by_pr_then_id(self, mod: Any) -> None:
        admitted = [
            admitted_row(9, "R1"),
            admitted_row(7, "R2"),
            admitted_row(7, "R1"),
            admitted_row(8, "R5"),
        ]

        rows = mod.finding_rows(admitted, {})

        assert [(r["pr"], r["id"]) for r in rows] == [(7, "R1"), (7, "R2"), (8, "R5"), (9, "R1")]

    def test_a_thread_with_no_label_gets_null_for_every_label_key(self, mod: Any) -> None:
        rows = mod.finding_rows([admitted_row(7000, "R1")], {"other": {"theme": "t"}})

        assert {k: rows[0][k] for k in mod.LABEL_KEYS} == dict.fromkeys(mod.LABEL_KEYS)

    def test_a_label_fills_its_keys_and_leaves_the_rest_null(self, mod: Any) -> None:
        a = admitted_row(7000, "R1")
        labels = {a["url"]: {"theme": "t", "pattern": "p", "url": "ignored", "extra": 1}}

        got = mod.finding_rows([a], labels)[0]

        assert got["theme"] == "t"
        assert got["pattern"] == "p"
        assert got["summary"] is None
        assert "extra" not in got

    def test_a_label_does_not_overwrite_the_admitted_fields(self, mod: Any) -> None:
        a = admitted_row(7000, "R1")
        labels = {a["url"]: {"id": "R999", "pr": 1, "theme": "t"}}

        got = mod.finding_rows([a], labels)[0]

        assert (got["id"], got["pr"]) == ("R1", 7000)

    def test_no_admitted_rows_gives_no_rows(self, mod: Any) -> None:
        assert mod.finding_rows([], {}) == []


class TestLabelInput:
    def test_only_rows_whose_label_lacks_the_key_are_returned(self, mod: Any) -> None:
        done, none_yet, null_theme, other_key = (
            admitted_row(7000, "R1"),
            admitted_row(7000, "R2"),
            admitted_row(7000, "R3"),
            admitted_row(7000, "R4"),
        )
        labels = {
            done["url"]: {"theme": "t"},
            null_theme["url"]: {"theme": None},
            other_key["url"]: {"pattern": "p"},
        }

        got = mod.label_input([done, none_yet, null_theme, other_key], labels, "theme")

        assert [r["id"] for r in got] == ["R2", "R3", "R4"]

    def test_the_key_argument_selects_the_gap(self, mod: Any) -> None:
        a, b = admitted_row(7000, "R1"), admitted_row(7000, "R2")
        labels = {a["url"]: {"theme": "t"}, b["url"]: {"theme": "t", "pattern": "p"}}

        assert [r["id"] for r in mod.label_input([a, b], labels, "pattern")] == ["R1"]
        assert mod.label_input([a, b], labels, "theme") == []

    def test_reply_comes_from_first_reply_and_columns_are_fixed(self, mod: Any) -> None:
        a = admitted_row(7000, "R1")
        a["first_reply"] = "Fixed in 1234567."

        got = mod.label_input([a], {}, "theme")[0]

        assert got["reply"] == "Fixed in 1234567."
        assert list(got) == [
            "id", "opener", "pr", "title", "path", "line", "split", "url", "body", "reply",
        ]  # fmt: skip
        assert got["title"] == "ignored"
        assert got["body"] == "text"

    def test_rows_sort_by_pr_then_id(self, mod: Any) -> None:
        admitted = [admitted_row(9, "R1"), admitted_row(7, "R2"), admitted_row(7, "R1")]

        got = mod.label_input(admitted, {}, "theme")

        assert [(r["pr"], r["id"]) for r in got] == [(7, "R1"), (7, "R2"), (9, "R1")]

    def test_a_fully_labeled_set_gives_nothing(self, mod: Any) -> None:
        a = admitted_row(7000, "R1")

        assert mod.label_input([a], {a["url"]: {"theme": "t"}}, "theme") == []


class TestRender:
    def test_one_json_object_per_line_with_a_trailing_newline(self, mod: Any) -> None:
        text = mod.render([{"a": 1}, {"b": [2, 3]}])

        assert text == '{"a": 1}\n{"b": [2, 3]}\n'
        assert [json.loads(line) for line in text.splitlines()] == [{"a": 1}, {"b": [2, 3]}]

    def test_non_ascii_text_is_kept_not_escaped(self, mod: Any) -> None:
        text = mod.render([{"s": "café ✓"}])

        assert "café ✓" in text
        assert "\\u" not in text

    def test_no_rows_renders_empty(self, mod: Any) -> None:
        assert mod.render([]) == ""

    def test_embedded_newlines_stay_inside_one_line(self, mod: Any) -> None:
        text = mod.render([{"s": "a\nb"}])

        assert len(text.splitlines()) == 1


class TestStats:
    def test_admitted_by_opener_keys_are_split_dot_opener(self, mod: Any) -> None:
        admitted = [
            admitted_row(7000, "R1", "derive", "cursor"),
            admitted_row(7001, "R2", "derive", "cursor"),
            admitted_row(7002, "R3", "derive", "self"),
            admitted_row(7400, "R4", "heldout", "cursor"),
        ]

        got = mod.stats(admitted, {"derive.threads": 3})

        assert got["admitted_by_opener"] == {
            "derive.cursor": 2,
            "derive.self": 1,
            "heldout.cursor": 1,
        }
        assert got["funnel"] == {"derive.threads": 3}

    def test_pull_requests_count_distinct_prs_per_split(self, mod: Any) -> None:
        admitted = [
            admitted_row(7000, "R1", "derive"),
            admitted_row(7000, "R2", "derive"),
            admitted_row(7001, "R3", "derive"),
            admitted_row(7400, "R4", "heldout"),
            admitted_row(7400, "R5", "heldout"),
        ]

        assert mod.stats(admitted, {})["pull_requests"] == {"derive": 2, "heldout": 1}

    def test_nothing_admitted_gives_zero_counts(self, mod: Any) -> None:
        assert mod.stats([], {}) == {
            "funnel": {},
            "admitted_by_opener": {},
            "pull_requests": {"derive": 0, "heldout": 0},
        }


def fake_git(args: tuple[str, ...]) -> str | None:
    """Canned git output that lets one thread on a.py pass every admission step."""
    if args[0] == "rev-parse":
        return FIX + "\n"
    if args[0] == "cat-file":
        return ""
    if args[0] == "show":
        return "a.py\0"
    if args[0] == "merge-base" and "--is-ancestor" in args:
        return ""
    if args[0] == "merge-base":
        return MB + "\n"
    if args[:2] == ("diff", "--name-only"):
        return "a.py\0"
    if args[0] == "diff":
        return "diff text"
    raise AssertionError(f"unexpected git call {args}")


def dump_payload() -> dict[str, Any]:
    return {
        "mined_on": "2026-11-28",
        "pull_requests": [
            pull(7000, "alice", accepted_thread(1)),
            pull(7400, "alice", accepted_thread(2, opener="cursor")),
            pull(7001, "alice", thread(comment("bob", "human", 3))),
        ],
    }


@pytest.fixture
def env(mod: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(dump_payload()), encoding="utf-8")
    prior = tmp_path / "prior" / "labels.jsonl"
    prior.parent.mkdir()
    monkeypatch.setattr(mod, "git_run", fake_git)
    monkeypatch.setattr(mod, "PRIOR_LABELS", prior)
    return {"dump": dump, "out": tmp_path / "out", "prior": prior, "tmp": tmp_path}


def run(mod: Any, env: dict[str, Path], *extra: str) -> int:
    return mod.main(["--dump", str(env["dump"]), "--out-dir", str(env["out"]), *extra])


class TestMainWrite:
    def test_writes_findings_and_returns_0(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = run(mod, env)

        target = env["out"] / "findings.jsonl"
        written = [json.loads(x) for x in target.read_text(encoding="utf-8").splitlines()]
        assert code == 0
        assert [(r["pr"], r["id"], r["opener"], r["split"]) for r in written] == [
            (7000, "R1", "coderabbit", "derive"),
            (7400, "R2", "cursor", "heldout"),
        ]
        assert list(written[0]) == list(mod.FINDING_KEYS)
        assert written[0]["fix"] == FIX
        assert written[0]["merge_base"] == MB
        assert json.loads(capsys.readouterr().out) == {"findings": 2, "written": str(target)}

    def test_labels_merge_across_the_out_dir_and_prior_files(
        self, mod: Any, env: dict[str, Path]
    ) -> None:
        env["out"].mkdir()
        url = f"{URL_PREFIX}1"
        write_jsonl(env["out"] / "labels.jsonl", [{"url": url, "pattern": "p"}])
        write_jsonl(env["prior"], [{"url": url, "theme": "t", "summary": "s", "pattern": "old"}])

        run(mod, env)

        first = json.loads(
            (env["out"] / "findings.jsonl").read_text(encoding="utf-8").splitlines()[0]
        )
        assert (first["pattern"], first["theme"], first["summary"]) == ("p", "t", "s")

    def test_a_rebuild_overwrites_a_stale_file(self, mod: Any, env: dict[str, Path]) -> None:
        env["out"].mkdir()
        target = env["out"] / "findings.jsonl"
        target.write_text("stale\n", encoding="utf-8")

        run(mod, env)

        assert "stale" not in target.read_text(encoding="utf-8")


class TestMainCheck:
    def test_a_matching_file_returns_0_and_is_untouched(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        run(mod, env)
        target = env["out"] / "findings.jsonl"
        before = target.read_bytes()
        capsys.readouterr()

        code = run(mod, env, "--check")

        assert code == 0
        assert json.loads(capsys.readouterr().out) == {"findings": 2, "matches": True}
        assert target.read_bytes() == before

    def test_a_differing_file_returns_1_and_is_not_rewritten(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        env["out"].mkdir()
        target = env["out"] / "findings.jsonl"
        target.write_text("different\n", encoding="utf-8")

        code = run(mod, env, "--check")

        assert code == 1
        assert json.loads(capsys.readouterr().out)["matches"] is False
        assert target.read_text(encoding="utf-8") == "different\n"

    def test_a_missing_file_returns_1_and_writes_nothing(
        self, mod: Any, env: dict[str, Path]
    ) -> None:
        code = run(mod, env, "--check")

        assert code == 1
        assert not env["out"].exists()


class TestMainStats:
    def test_prints_json_and_writes_nothing(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = run(mod, env, "--stats")

        got = json.loads(capsys.readouterr().out)
        assert code == 0
        assert not env["out"].exists()
        assert got["admitted_by_opener"] == {"derive.coderabbit": 1, "heldout.cursor": 1}
        assert got["pull_requests"] == {"derive": 1, "heldout": 1}
        assert got["funnel"]["derive.threads"] == 1
        assert got["funnel"]["heldout.admitted"] == 1

    def test_stats_does_not_touch_an_existing_findings_file(
        self, mod: Any, env: dict[str, Path]
    ) -> None:
        env["out"].mkdir()
        target = env["out"] / "findings.jsonl"
        target.write_text("keep\n", encoding="utf-8")

        run(mod, env, "--stats")

        assert target.read_text(encoding="utf-8") == "keep\n"


class TestMainLabelInput:
    def test_writes_the_unlabeled_rows_and_returns_0(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        out_file = env["tmp"] / "deep" / "dir" / "label_input.jsonl"

        code = run(mod, env, "--label-input", str(out_file))

        rows = [json.loads(x) for x in out_file.read_text(encoding="utf-8").splitlines()]
        assert code == 0
        assert [r["id"] for r in rows] == ["R1", "R2"]
        assert rows[0]["reply"] == "Fixed in abcdef1."
        assert rows[0]["body"] == "finding"
        assert json.loads(capsys.readouterr().out) == {"label_input": 2}
        assert not (env["out"] / "findings.jsonl").exists()

    def test_labeled_threads_are_left_out(self, mod: Any, env: dict[str, Path]) -> None:
        env["out"].mkdir()
        write_jsonl(env["out"] / "labels.jsonl", [{"url": f"{URL_PREFIX}1", "theme": "t"}])
        out_file = env["tmp"] / "li.jsonl"

        run(mod, env, "--label-input", str(out_file))

        rows = [json.loads(x) for x in out_file.read_text(encoding="utf-8").splitlines()]
        assert [r["id"] for r in rows] == ["R2"]

    def test_label_key_selects_the_missing_field(self, mod: Any, env: dict[str, Path]) -> None:
        env["out"].mkdir()
        write_jsonl(env["out"] / "labels.jsonl", [{"url": f"{URL_PREFIX}1", "theme": "t"}])
        out_file = env["tmp"] / "li.jsonl"

        run(mod, env, "--label-input", str(out_file), "--label-key", "pattern")

        rows = [json.loads(x) for x in out_file.read_text(encoding="utf-8").splitlines()]
        assert [r["id"] for r in rows] == ["R1", "R2"]

    @pytest.mark.parametrize("other_mode", ["--stats", "--check"])
    def test_label_input_rejects_conflicting_mode(
        self, mod: Any, env: dict[str, Path], other_mode: str
    ) -> None:
        out_file = env["tmp"] / "li.jsonl"
        with pytest.raises(SystemExit) as exc:
            run(mod, env, "--label-input", str(out_file), other_mode)
        assert exc.value.code == 2
        assert not out_file.exists()


class TestMainErrors:
    def test_a_missing_dump_returns_2(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        env["dump"].unlink()

        code = run(mod, env)

        assert code == 2
        assert capsys.readouterr().err.startswith("error:")
        assert not env["out"].exists()

    def test_invalid_json_returns_2(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        env["dump"].write_text("{not json", encoding="utf-8")

        assert run(mod, env) == 2
        assert "error:" in capsys.readouterr().err

    def test_undecodable_bytes_return_2(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        env["dump"].write_bytes(b"\xff\xfe\x00bad")

        assert run(mod, env) == 2
        assert "error:" in capsys.readouterr().err

    def test_a_malformed_dump_shape_returns_2(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        env["dump"].write_text(json.dumps({"pull_requests": None}), encoding="utf-8")

        assert run(mod, env) == 2
        assert "pull_requests" in capsys.readouterr().err

    def test_a_label_row_without_url_returns_2_naming_the_file(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        env["out"].mkdir()
        (env["out"] / "labels.jsonl").write_text('{"theme": "t"}\n', encoding="utf-8")

        code = run(mod, env)

        assert code == 2
        assert "labels.jsonl line 1 has no url" in capsys.readouterr().err
        assert not (env["out"] / "findings.jsonl").exists()

    def test_a_git_runtime_error_returns_3(
        self,
        mod: Any,
        env: dict[str, Path],
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def broken(args: tuple[str, ...]) -> str | None:
            raise RuntimeError("git timed out")

        monkeypatch.setattr(mod, "git_run", broken)

        code = run(mod, env)

        assert code == 3
        assert "error: git timed out" in capsys.readouterr().err
        assert not env["out"].exists()

    def test_a_missing_dump_argument_exits_with_argparse_code_2(self, mod: Any) -> None:
        with pytest.raises(SystemExit) as raised:
            mod.main([])

        assert raised.value.code == 2
