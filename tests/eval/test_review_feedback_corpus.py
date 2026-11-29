"""Tests for scripts/eval/build_review_feedback_corpus.py.

The git seam is a callable over an argv tuple. ``main`` tests replace
``git_run`` with a dispatcher on the git subcommand, so the real admission
steps in ``_third_party_gap_build.admit`` run against canned git output.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.eval._third_party_gap_test_support import load_script

REVIEWED, FIX, BASE, MB = "a" * 40, "f" * 40, "b" * 40, "c" * 40
URL_PREFIX = "https://github.com/o/r/pull/1#discussion_r"
BOT = "coderabbitai[bot]"


@pytest.fixture
def mod() -> Any:
    return load_script("build_review_feedback_corpus")


def comment(login: str, body: str = "x", n: int = 1, commit: str = REVIEWED) -> dict[str, Any]:
    return {
        "author": {"login": login},
        "body": body,
        "originalCommit": {"oid": commit},
        "url": f"{URL_PREFIX}{n}",
    }


def thread(*comments: dict[str, Any], path: str = "a.py", line: int = 4) -> dict[str, Any]:
    return {"path": path, "originalLine": line, "isResolved": True, "comments": list(comments)}


def pull(number: int, author: str, *threads: dict[str, Any]) -> dict[str, Any]:
    return {
        "number": number,
        "baseRefOid": BASE,
        "author": {"login": author},
        "title": f"pr {number}",
        "reviewThreads": list(threads),
    }


def accepted_thread(n: int = 1, opener: str = BOT) -> dict[str, Any]:
    return thread(comment(opener, "finding", n), comment("alice", "Fixed in abcdef1."))


def row(pr: int, rid: str | None, disposition: str = "accepted") -> dict[str, Any]:
    return {"pr": pr, "id": rid, "disposition": disposition, "first_reply": "Fixed in abcdef1."}


def admitted_row(
    pr: int, rid: str, split: str = "derive", opener: str = "cursor"
) -> dict[str, Any]:
    return {
        "id": rid,
        "opener": opener,
        "pr": pr,
        "title": "ignored",
        "path": "a.py",
        "line": 4,
        "commit": REVIEWED,
        "merge_base": MB,
        "fix": FIX,
        "split": split,
        "url": f"u{pr}{rid}",
        "body": "text",
        "first_reply": "Fixed in abcdef1.",
        "disposition": "accepted",
        "diff_chars_all": 9,
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


class TestThreadId:
    def test_discussion_anchor_gives_r_id(self, mod: Any) -> None:
        assert mod.thread_id("https://github.com/o/r/pull/1#discussion_r123") == "R123"

    @pytest.mark.parametrize(
        "url",
        [
            "https://github.com/o/r/pull/1",
            "https://github.com/o/r/pull/1#discussion_r123/extra",
            "https://github.com/o/r/pull/1#issuecomment-5",
            "",
            None,
        ],
    )
    def test_no_comment_id_gives_none(self, mod: Any, url: str | None) -> None:
        assert mod.thread_id(url) is None


class TestSplitOf:
    def test_last_derive_pr(self, mod: Any) -> None:
        assert mod.split_of(7380) == "derive"

    def test_first_heldout_pr(self, mod: Any) -> None:
        assert mod.split_of(7381) == "heldout"

    def test_far_above_the_cutoff_is_heldout(self, mod: Any) -> None:
        assert mod.split_of(99999) == "heldout"


class TestOpenerKind:
    def test_known_bot_gives_its_name(self, mod: Any) -> None:
        assert mod.opener_kind(thread(comment(BOT)), "alice") == "coderabbit"

    def test_the_author_gives_self(self, mod: Any) -> None:
        assert mod.opener_kind(thread(comment("alice")), "alice") == "self"

    def test_another_human_gives_none(self, mod: Any) -> None:
        assert mod.opener_kind(thread(comment("bob")), "alice") is None

    def test_a_thread_with_no_comments_gives_none(self, mod: Any) -> None:
        assert mod.opener_kind({"comments": []}, "alice") is None

    def test_a_thread_with_no_comments_key_gives_none(self, mod: Any) -> None:
        assert mod.opener_kind({}, "alice") is None

    def test_an_opener_with_no_login_never_matches_an_empty_author(self, mod: Any) -> None:
        gone = {"author": None, "body": "x"}

        assert mod.opener_kind({"comments": [gone]}, "") is None


class TestThreadRows:
    def test_pull_requests_below_the_window_are_dropped(self, mod: Any) -> None:
        prs = [
            pull(mod.WINDOW_FIRST_PR - 1, "alice", accepted_thread(1)),
            pull(mod.WINDOW_FIRST_PR, "alice", accepted_thread(2)),
        ]

        rows = mod.thread_rows(prs)

        assert [r["pr"] for r in rows] == [mod.WINDOW_FIRST_PR]
        assert rows[0]["id"] == "R2"

    def test_window_start_is_5433(self, mod: Any) -> None:
        assert mod.WINDOW_FIRST_PR == 5433

    def test_an_opener_that_is_neither_bot_nor_author_is_dropped(self, mod: Any) -> None:
        prs = [
            pull(
                6000,
                "alice",
                thread(comment("bob", "human note", 1)),
                accepted_thread(2),
                thread(comment("alice", "own note", 3)),
            )
        ]

        rows = mod.thread_rows(prs)

        assert [(r["id"], r["opener"]) for r in rows] == [("R2", "coderabbit"), ("R3", "self")]

    def test_body_is_cut_to_body_chars(self, mod: Any) -> None:
        long = "a" * (mod.BODY_CHARS + 500)
        prs = [pull(6000, "alice", thread(comment(BOT, long, 1)))]

        rows = mod.thread_rows(prs)

        assert rows[0]["body"] == "a" * mod.BODY_CHARS

    def test_a_short_body_is_kept_whole(self, mod: Any) -> None:
        prs = [pull(6000, "alice", thread(comment(BOT, "short", 1)))]

        assert mod.thread_rows(prs)[0]["body"] == "short"

    def test_first_reply_is_the_authors_first_reply_only(self, mod: Any) -> None:
        t = thread(
            comment(BOT, "finding", 1),
            comment("bob", "Fixed in 1111111."),
            comment("alice", "Fixed in 2222222."),
            comment("alice", "Fixed in 3333333."),
        )

        rows = mod.thread_rows([pull(6000, "alice", t)])

        assert rows[0]["first_reply"] == "Fixed in 2222222."

    def test_first_reply_is_empty_without_an_author_reply(self, mod: Any) -> None:
        t = thread(comment(BOT, "finding", 1), comment("bob", "Fixed in 1111111."))

        assert mod.thread_rows([pull(6000, "alice", t)])[0]["first_reply"] == ""

    def test_first_reply_is_cut_to_600_chars(self, mod: Any) -> None:
        t = thread(comment(BOT, "finding", 1), comment("alice", "Fixed in abcdef1. " + "z" * 900))

        assert len(mod.thread_rows([pull(6000, "alice", t)])[0]["first_reply"]) == 600

    def test_row_fields_come_from_the_thread_and_first_comment(self, mod: Any) -> None:
        prs = [pull(6000, "alice", accepted_thread(77))]

        got = mod.thread_rows(prs)[0]

        assert got["id"] == "R77"
        assert got["url"] == f"{URL_PREFIX}77"
        assert got["commit"] == REVIEWED
        assert got["path"] == "a.py"
        assert got["line"] == 4
        assert got["title"] == "pr 6000"
        assert got["disposition"] == "accepted"

    def test_a_rejecting_reply_from_another_human_blocks_acceptance(self, mod: Any) -> None:
        t = thread(
            comment(BOT, "finding", 1),
            comment("bob", "False positive, generated copy."),
            comment("alice", "Fixed in abcdef1."),
        )

        got = mod.thread_rows([pull(6000, "alice", t)])[0]

        assert got["first_reply"] == "Fixed in abcdef1."
        assert got["disposition"] == "accepted"

    def test_line_falls_back_to_current_line(self, mod: Any) -> None:
        t = thread(comment(BOT, "x", 1))
        del t["originalLine"]
        t["line"] = 9

        assert mod.thread_rows([pull(6000, "alice", t)])[0]["line"] == 9

    def test_a_missing_commit_object_gives_none(self, mod: Any) -> None:
        first = comment(BOT, "x", 1)
        first["originalCommit"] = None

        assert mod.thread_rows([pull(6000, "alice", thread(first))])[0]["commit"] is None

    def test_a_pull_request_without_threads_gives_no_rows(self, mod: Any) -> None:
        bare = {"number": 6000, "baseRefOid": BASE, "author": {"login": "alice"}}

        assert mod.thread_rows([bare]) == []


class TestAdmitAll:
    def test_funnel_counts_every_step_and_admitted_rows_carry_split(
        self, mod: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[tuple[int, str, object]] = []
        outcomes = {"R1": "admitted", "R2": "no_sha", "R3": "admitted", "R6": "admitted"}

        def fake_admit(r: dict[str, Any], base: str, git: object) -> tuple[str, Any]:
            seen.append((r["pr"], base, git))
            outcome = outcomes[r["id"]]
            return outcome, ({**r, "fix": FIX} if outcome == "admitted" else None)

        monkeypatch.setattr(mod.build, "admit", fake_admit)
        sentinel = object()
        rows = [
            row(7000, "R1"),
            row(7000, "R2"),
            row(7000, "R4", "rejected"),
            row(7000, None),
            row(7400, "R3"),
            row(7400, "R5", "unclear"),
            row(7380, "R6"),
        ]
        base_of = {7000: "base7000", 7380: "base7380", 7400: "base7400"}

        admitted, funnel = mod.admit_all(rows, base_of, sentinel)  # type: ignore[arg-type]

        assert funnel == {
            "derive.accepted": 4,
            "derive.admitted": 2,
            "derive.no_id": 1,
            "derive.no_sha": 1,
            "derive.threads": 5,
            "heldout.accepted": 1,
            "heldout.admitted": 1,
            "heldout.threads": 2,
        }
        assert [(a["id"], a["split"]) for a in admitted] == [
            ("R1", "derive"),
            ("R3", "heldout"),
            ("R6", "derive"),
        ]
        assert all(a["fix"] == FIX for a in admitted)
        assert seen == [
            (7000, "base7000", sentinel),
            (7000, "base7000", sentinel),
            (7400, "base7400", sentinel),
            (7380, "base7380", sentinel),
        ]

    def test_an_accepted_row_with_no_id_is_not_admitted_nor_sent_to_admit(
        self, mod: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[object] = []

        def fake_admit(r: dict[str, Any], base: str, git: object) -> tuple[str, Any]:
            calls.append(r)
            return "admitted", r

        monkeypatch.setattr(mod.build, "admit", fake_admit)

        admitted, funnel = mod.admit_all([row(7000, None)], {7000: BASE}, lambda _a: "")

        assert admitted == []
        assert calls == []
        assert funnel == {"derive.accepted": 1, "derive.no_id": 1, "derive.threads": 1}

    def test_a_dropped_outcome_is_counted_but_not_admitted(
        self, mod: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(mod.build, "admit", lambda r, b, g: ("fix_misses_path", None))

        admitted, funnel = mod.admit_all([row(7400, "R1")], {7400: BASE}, lambda _a: "")

        assert admitted == []
        assert funnel["heldout.fix_misses_path"] == 1

    def test_no_rows_gives_empty_results(self, mod: Any) -> None:
        assert mod.admit_all([], {}, lambda _a: "") == ([], {})

    def test_funnel_keys_are_sorted(self, mod: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(mod.build, "admit", lambda r, b, g: ("no_sha", None))

        _, funnel = mod.admit_all([row(7400, "R1"), row(7000, "R2")], {7400: "x", 7000: "y"}, None)  # type: ignore[arg-type]

        assert list(funnel) == sorted(funnel)


class TestLoadLabels:
    def test_labels_merge_per_key_and_the_first_path_wins_each_key(
        self, mod: Any, tmp_path: Path
    ) -> None:
        first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(first, [{"url": "U", "id": "R1", "pattern": "x"}])
        write_jsonl(second, [{"url": "U", "theme": "t", "summary": "s", "pattern": "old"}])

        got = mod.load_labels([first, second])

        assert got == {"U": {"url": "U", "id": "R1", "pattern": "x", "theme": "t", "summary": "s"}}

    def test_a_null_in_the_first_file_does_not_block_the_second(
        self, mod: Any, tmp_path: Path
    ) -> None:
        first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(first, [{"url": "U", "theme": None, "pattern": "x"}])
        write_jsonl(second, [{"url": "U", "theme": "t", "pattern": "old"}])

        got = mod.load_labels([first, second])

        assert got["U"]["theme"] == "t"
        assert got["U"]["pattern"] == "x"

    def test_a_null_in_every_file_stays_null(self, mod: Any, tmp_path: Path) -> None:
        only = tmp_path / "a.jsonl"
        write_jsonl(only, [{"url": "U", "theme": None}])

        assert mod.load_labels([only])["U"]["theme"] is None

    def test_a_falsy_non_null_value_is_kept_over_a_later_value(
        self, mod: Any, tmp_path: Path
    ) -> None:
        first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
        write_jsonl(first, [{"url": "U", "mechanical": False, "summary": ""}])
        write_jsonl(second, [{"url": "U", "mechanical": True, "summary": "later"}])

        got = mod.load_labels([first, second])["U"]

        assert got["mechanical"] is False
        assert got["summary"] == ""

    def test_a_missing_file_is_skipped(self, mod: Any, tmp_path: Path) -> None:
        present = tmp_path / "b.jsonl"
        write_jsonl(present, [{"url": "U", "theme": "t"}])

        got = mod.load_labels([tmp_path / "absent.jsonl", present])

        assert got == {"U": {"url": "U", "theme": "t"}}

    def test_no_paths_gives_no_labels(self, mod: Any) -> None:
        assert mod.load_labels([]) == {}

    def test_blank_lines_are_skipped(self, mod: Any, tmp_path: Path) -> None:
        path = tmp_path / "a.jsonl"
        path.write_text(
            '\n{"url": "U1", "theme": "a"}\n   \n\t\n{"url": "U2", "theme": "b"}\n\n',
            encoding="utf-8",
        )

        got = mod.load_labels([path])

        assert sorted(got) == ["U1", "U2"]

    @pytest.mark.parametrize(
        "bad_row",
        [{"theme": "t"}, {"url": 5, "theme": "t"}, {"url": None}, [], None],
    )
    def test_a_row_without_a_string_url_names_the_file_and_line(
        self, mod: Any, tmp_path: Path, bad_row: object
    ) -> None:
        path = tmp_path / "labels.jsonl"
        text = json.dumps({"url": "U"}) + "\n\n" + json.dumps(bad_row) + "\n"
        path.write_text(text, encoding="utf-8")

        with pytest.raises(ValueError, match=r"labels\.jsonl line 3 has no url"):
            mod.load_labels([path])

    def test_a_malformed_json_line_raises_value_error(self, mod: Any, tmp_path: Path) -> None:
        path = tmp_path / "labels.jsonl"
        path.write_text("{not json\n", encoding="utf-8")

        with pytest.raises(ValueError):
            mod.load_labels([path])

    def test_rows_for_different_urls_stay_apart(self, mod: Any, tmp_path: Path) -> None:
        path = tmp_path / "a.jsonl"
        write_jsonl(path, [{"url": "U1", "theme": "a"}, {"url": "U2", "theme": "b"}])

        got = mod.load_labels([path])

        assert got["U1"]["theme"] == "a"
        assert got["U2"]["theme"] == "b"

    def test_non_ascii_labels_are_read_as_utf_8(self, mod: Any, tmp_path: Path) -> None:
        path = tmp_path / "a.jsonl"
        path.write_text(
            json.dumps({"url": "U", "summary": "café ✓"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        assert mod.load_labels([path])["U"]["summary"] == "café ✓"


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

    def test_label_input_wins_over_stats(
        self, mod: Any, env: dict[str, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        out_file = env["tmp"] / "li.jsonl"

        run(mod, env, "--label-input", str(out_file), "--stats")

        assert json.loads(capsys.readouterr().out) == {"label_input": 2}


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
