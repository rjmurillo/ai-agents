"""Tests for scripts/friction_judge/corrections.py (issue #8207).

The SQLite store and the other files are real. Only the case tree and the clock are mocked.
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from scripts.friction_judge import corrections, typed_turns
from scripts.validation.check_correction_cases import digest
from tests.ci.publish_wiki_helpers import symlink_or_skip

NOW = datetime(2026, 12, 29, tzinfo=UTC)
SINCE, UNTIL = "2026-11-29T00:00:00Z", "2026-12-29T00:00:00Z"
CONFIG = {
    "slug_contains": ["ai-agents"],
    "exclude_branch_prefixes": ["eval/"],
    "exclude_cwd_patterns": [],
}


def _store(path: Path, messages: list[dict[str, str]]) -> Path:
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE projection_projects (project_id, title);"
        "CREATE TABLE orchestration_v2_projection_threads (thread_id, project_id);"
        "CREATE TABLE orchestration_v2_projection_messages"
        " (thread_id, role, created_at, payload_json);"
        "INSERT INTO projection_projects VALUES ('p1', 'ai-agents'), ('p2', 'other');"
        "INSERT INTO orchestration_v2_projection_threads"
        " VALUES ('thread-1', 'p1'), ('thread-2', 'p1'), ('thread-other', 'p2');"
    )
    for m in messages:
        payload = json.dumps({"text": m["text"], "createdBy": m.get("by", "user")})
        db.execute(
            "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, ?, ?)",
            (m.get("thread", "thread-1"), m.get("role", "user"), m["at"], payload),
        )
    db.commit()
    db.close()
    return path


def _transcript(root: Path, records: list[dict[str, Any]], name: str = "s1") -> Path:
    path = root / "projects" / "-src-ai-agents" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def _said(
    kind: str, text: object, at: str = "2026-12-20T00:00:00Z", **extra: Any
) -> dict[str, Any]:
    return {"type": kind, "timestamp": at, "message": {"content": text}, "cwd": "/w", **extra}


def _typed(text: str, at: str = "2026-12-20T00:00:01Z", **extra: Any) -> dict[str, Any]:
    return _said("user", text, at, promptSource="typed", **extra)


@pytest.fixture
def cases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "cases"
    root.mkdir()
    monkeypatch.setattr(corrections, "CASES_ROOT", root)
    return root


def _case(root: Path, name: str, key: str) -> None:
    (root / name / "graders").mkdir(parents=True)
    tags = json.dumps(["corpus:correction", f"correction:{key}"])
    text = f'---\nname: "{name}"\nexpected_outcome: "Rule for {key}."\ntags: {tags}\n---\nTask.\n'
    (root / name / "prompt.md").write_text(text, encoding="utf-8")


def _turns(*sessions: str) -> list[dict[str, Any]]:
    return [
        {"id": f"c{n}", "session": s, "timestamp": f"2026-12-2{n}T00:00:00Z", "text": "stop that"}
        for n, s in enumerate(sessions, 1)
    ]


def _label(n: int, key: str = "ask-first", rule: str = "Ask before a change.") -> dict[str, Any]:
    return {"id": f"c{n}", "correction": True, "key": key, "rule": rule}


# --- collect ---


def test_t3_reads_only_what_a_person_typed_in_this_project(tmp_path: Path) -> None:
    store = _store(
        tmp_path / "s.sqlite",
        [
            *(
                {
                    "role": "assistant",
                    "by": "agent",
                    "at": f"2026-12-20T00:00:0{n}Z",
                    "text": f"a{n}",
                }
                for n in range(1, 6)
            ),
            {"at": "2026-12-20T00:01:00Z", "text": "typed"},
            {"at": "2026-12-20T00:02:00Z", "text": "from an agent", "by": "agent"},
            {"at": "2026-12-20T00:03:00Z", "text": "other project", "thread": "thread-other"},
            {"at": "2026-11-01T00:00:00Z", "text": "too old"},
            {"at": UNTIL, "text": "too new"},
        ],
    )
    turns = typed_turns.t3_turns(store, "ai-agents", SINCE, UNTIL)
    assert [(t.session, t.text, t.before) for t in turns] == [
        ("thread-1", "typed", ["a3", "a4", "a5"])
    ]


def test_a_missing_or_foreign_t3_store_is_unavailable(tmp_path: Path) -> None:
    broken = tmp_path / "broken.sqlite"
    broken.write_text("not a database, but long enough to look like one" * 30, encoding="utf-8")
    # A project that was renamed would otherwise read as a week with no message.
    renamed = _store(tmp_path / "renamed.sqlite", [])
    for store, project in (
        (tmp_path / "none.sqlite", "ai-agents"),
        (broken, "ai-agents"),
        (renamed, "new-name"),
    ):
        with pytest.raises(typed_turns.CorrectionsError) as caught:
            typed_turns.t3_turns(store, project, SINCE, UNTIL)
        assert caught.value.code == 3


def test_terminal_sessions_give_typed_prompts_with_the_agent_text_before(tmp_path: Path) -> None:
    _transcript(
        tmp_path,
        [
            _said("assistant", [{"type": "text", "text": "I did X"}, {"type": "tool_use"}]),
            _said("user", "a T3 or SDK prompt", promptSource="sdk"),
            _said("user", [{"type": "tool_result", "content": "output"}]),
            _typed("no, do Y"),
            _typed("copied by a fork", forkedFrom={"sessionId": "s0"}),
            _typed("too old", at="2026-11-01T00:00:00Z"),
        ],
    )
    _transcript(tmp_path, [_typed("eval prompt", gitBranch="eval/x")], name="s2")
    _transcript(tmp_path, [], name="s3")
    since = datetime(2026, 11, 29, tzinfo=UTC)
    turns = typed_turns.claude_turns(tmp_path, CONFIG, since, UNTIL)
    assert [(t.session, t.text, t.before) for t in turns] == [("s1", "no, do Y", ["I did X"])]


def _queued(prompt: object, sender: str = "human") -> dict[str, Any]:
    attachment = {"type": "queued_command", "prompt": prompt, "origin": {"kind": sender}}
    return {"type": "attachment", "timestamp": "2026-12-20T00:00:02Z", "attachment": attachment}


def test_a_message_sent_while_the_agent_works_is_read(tmp_path: Path) -> None:
    human: dict[str, Any] = {"promptSource": "queued", "origin": {"kind": "human"}}
    # Each shape is alone in its file, so the byte scan must find it too.
    _transcript(tmp_path, [_queued("stop")], name="s1")
    _transcript(tmp_path, [_queued([{"type": "text", "text": "not that"}])], name="s2")
    _transcript(tmp_path, [_said("user", "wait", **human)], name="s3")
    _transcript(tmp_path, [_queued("a task ended", "task-notification")], name="s4")
    _transcript(tmp_path, [_said("user", "from a peer", promptSource="queued")], name="s5")
    turns = typed_turns.claude_turns(tmp_path, CONFIG, datetime(2026, 11, 29, tzinfo=UTC), UNTIL)
    assert sorted((t.session, t.text) for t in turns) == [
        ("s1", "stop"),
        ("s2", "not that"),
        ("s3", "wait"),
    ]


def test_a_copied_session_is_not_a_second_session(tmp_path: Path) -> None:
    for name in ("s1", "s2"):
        _transcript(tmp_path, [_typed("no, do Y")], name=name)
    _transcript(tmp_path, [_typed("no, do Y", at="2026-12-21T00:00:00Z")], name="s3")
    turns = typed_turns.claude_turns(tmp_path, CONFIG, datetime(2026, 11, 29, tzinfo=UTC), UNTIL)
    assert sorted(t.timestamp for t in turns) == ["2026-12-20T00:00:01Z", "2026-12-21T00:00:00Z"]


@pytest.mark.parametrize("longer", ["s1", "s2"])
def test_a_copied_session_that_goes_on_is_still_one_session(tmp_path: Path, longer: str) -> None:
    for name in ("s1", "s2"):
        later = [_typed("again, do Y", at="2026-12-21T00:00:00Z")] if name == longer else []
        _transcript(tmp_path, [_typed("no, do Y"), *later], name=name)
    turns = typed_turns.claude_turns(tmp_path, CONFIG, datetime(2026, 11, 29, tzinfo=UTC), UNTIL)
    assert (len(turns), len({t.session for t in turns})) == (2, 1)


@pytest.mark.parametrize("order", ["abc", "cab", "bca"])
def test_a_copy_of_two_sessions_joins_them(tmp_path: Path, order: str) -> None:
    link = {"forkedFrom": {"sessionId": f"s{order.index('b')}"}}
    rows = {
        "a": [_typed("one")],
        "b": [_typed("two", at="2026-12-21T00:00:00Z")],
        "c": [_typed("one"), _typed("two", at="2026-12-21T00:00:00Z", **link)],
    }
    for n, name in enumerate(order):
        _transcript(tmp_path, rows[name], name=f"s{n}")
    turns = typed_turns.claude_turns(tmp_path, CONFIG, datetime(2026, 11, 29, tzinfo=UTC), UNTIL)
    assert ({t.text for t in turns}, len({t.session for t in turns})) == ({"one", "two"}, 1)


@pytest.mark.usefixtures("cases")
def test_collect_names_a_source_it_could_not_read_and_writes_a_private_file(tmp_path: Path) -> None:
    store = _store(tmp_path / "s.sqlite", [{"at": "2026-12-20T00:00:00Z", "text": "typed"}])
    result = corrections.collect(tmp_path, store, tmp_path / "no-root", NOW, 30)
    assert result["turns"] == 1
    read = {"state": "ok", "turns": 1, "first_turn": "2026-12-20T00:00:00Z"}
    assert result["sources"]["t3"] == read
    assert result["sources"]["claude"]["state"].startswith("unavailable: ")
    written = tmp_path / "corrections.json"
    assert json.loads(written.read_text("utf-8"))["turns"][0]["id"] == "c1"
    assert stat.S_IMODE(written.stat().st_mode) == 0o600


@pytest.mark.usefixtures("cases")
def test_a_transcript_that_cannot_be_read_does_not_lose_the_other_source(tmp_path: Path) -> None:
    store = _store(tmp_path / "s.sqlite", [{"at": "2026-12-20T00:00:00Z", "text": "typed"}])
    _transcript(tmp_path, [_typed("x")]).with_name("s2.jsonl").mkdir()
    result = corrections.collect(tmp_path, store, tmp_path, NOW, 30)
    assert result["turns"] == 1
    assert result["sources"]["claude"]["state"].startswith("unavailable: ")


@pytest.mark.usefixtures("cases")
def test_a_root_with_no_recent_transcript_is_not_a_zero(tmp_path: Path) -> None:
    store = _store(tmp_path / "s.sqlite", [{"at": "2026-12-20T00:00:00Z", "text": "typed"}])
    old = _transcript(tmp_path, [_typed("x")])
    os.utime(old, (0, 0))
    result = corrections.collect(tmp_path, store, tmp_path, NOW, 30)
    assert "no transcript changed in the window" in result["sources"]["claude"]["state"]


@pytest.mark.parametrize("marker", ["directory", "file"])
def test_collect_refuses_a_directory_that_git_can_stage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], marker: str
) -> None:
    checkout = tmp_path / "checkout"
    inside = checkout / "scratch"
    inside.mkdir(parents=True)
    # A linked worktree has a .git file.
    if marker == "file":
        (checkout / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    else:
        (checkout / ".git").mkdir()
    link = tmp_path / "link"
    symlink_or_skip(link, inside)
    outside = tmp_path / "outside"
    outside.mkdir()
    symlink_or_skip(outside / "corrections.json", inside / "leak.json")
    store = _store(tmp_path / "s.sqlite", [{"at": "2026-12-20T00:00:00Z", "text": "typed"}])
    for run_dir in (inside, link, outside):
        argv = ["collect", "--run-dir", str(run_dir), "--t3-store", str(store)]
        assert corrections.main([*argv, "--transcripts", str(tmp_path / "none")]) == 2
        assert "is in a Git checkout" in capsys.readouterr().err
    assert list(inside.iterdir()) == []


def test_collect_hides_a_credential_that_a_person_typed(tmp_path: Path, cases: Path) -> None:
    _case(cases, "one", "ask-first")
    token = "ghp_" + "a1B2" * 9
    store = _store(tmp_path / "s.sqlite", [{"at": SINCE, "text": f"half an emoji \ud83d {token}"}])
    result = corrections.collect(tmp_path, store, tmp_path / "no-root", NOW, 30)
    assert result["turns"] == 1 and token not in (tmp_path / "corrections.json").read_text("utf-8")
    assert result["known"] == [{"key": "ask-first", "rule": "Rule for ask-first."}]


def test_collect_with_no_source_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["collect", "--run-dir", str(tmp_path), "--t3-store", str(tmp_path / "none")]
    assert corrections.main([*argv, "--transcripts", str(tmp_path / "none")]) == 3
    assert "no source of typed messages" in capsys.readouterr().err


# --- report ---


def test_a_correction_repeats_only_across_sessions(cases: Path) -> None:
    turns = _turns("s1", "s2", "s3", "s3", "s1")
    labels = [
        _label(1),
        _label(2),
        _label(3, "use-tmp"),
        _label(4, "use-tmp"),
        {"id": "c5", "correction": False},
    ]
    rows = corrections.repeated(corrections.check_labels(labels, turns), turns, {})
    assert [(r["key"], r["turns"], r["sessions"], r["cases"]) for r in rows] == [
        ("ask-first", 2, {"s1": "2026-12-21", "s2": "2026-12-22"}, [])
    ]
    assert corrections.cases_by_key(cases) == {}


@pytest.mark.parametrize(
    ("label", "message"),
    [
        ({"id": "c1", "correction": "yes"}, "must be true or false"),
        (_label(1, key="Not Kebab"), "kebab-case key"),
        (_label(1, key="k" * 61), "at most 60 characters"),
        (_label(1, rule=" "), "needs a rule"),
        (_label(1, rule="Always run the whole test suite before you push."), "quotes the message"),
        (_label(1, rule="Ask. " * 80), "one sentence of at most 300 characters"),
        (_label(1, rule="Use ghp_" + "a1B2" * 9), "with no credential"),
        (_label(9), "no such message"),
    ],
)
def test_a_bad_label_is_refused(label: dict[str, Any], message: str) -> None:
    turns = _turns("s1")
    turns[0]["text"] = "please run the whole test suite before you push"
    with pytest.raises(typed_turns.CorrectionsError, match=message) as caught:
        corrections.check_labels([label], turns)
    assert caught.value.code == 1


def test_each_message_needs_exactly_one_label() -> None:
    with pytest.raises(
        typed_turns.CorrectionsError, match="c1: labeled more than once; c2: no label"
    ):
        corrections.check_labels([_label(1), _label(1)], _turns("s1", "s2"))
    with pytest.raises(typed_turns.CorrectionsError, match="JSON list"):
        corrections.check_labels({"c1": True}, _turns("s1"))


def test_report_exits_1_until_the_repeated_correction_has_a_case(
    tmp_path: Path, cases: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    collected = {"window": {}, "sources": {}, "turns": _turns("s1", "s2")}
    (tmp_path / "corrections.json").write_text(json.dumps(collected), encoding="utf-8")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps([_label(1), _label(2)]), encoding="utf-8")
    usage = {"input_tokens": 100, "output_tokens": 20, "cache_creation_input_tokens": 3}
    judge = _transcript(
        tmp_path, [{**_said("assistant", "x"), "message": {"id": "m", "usage": usage}}]
    )
    argv = ["report", "--run-dir", str(tmp_path), "--labels", str(labels)]
    assert corrections.main([*argv, "--transcript", str(judge)]) == 1
    result = json.loads(capsys.readouterr().out)
    assert (result["corrections"], result["uncovered"]) == (2, ["ask-first"])
    assert (result["label_tokens"], result["tokens_per_repeated"]) == (123, 123)
    _case(cases, "asks", "ask-first")
    assert corrections.main(argv) == 0
    result = json.loads(capsys.readouterr().out)
    assert (result["uncovered"], result["repeated"][0]["cases"]) == ([], ["asks"])
    assert result["label_tokens"] is None


def test_labels_that_are_not_json_exit_1_so_the_agent_can_repair_them(tmp_path: Path) -> None:
    (tmp_path / "corrections.json").write_text('{"turns": []}', encoding="utf-8")
    (tmp_path / "labels.json").write_text("[]\nVERDICT: PASS", encoding="utf-8")
    argv = ["report", "--run-dir", str(tmp_path), "--labels", str(tmp_path / "labels.json")]
    assert corrections.main(argv) == 1


def test_report_with_a_missing_file_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["report", "--run-dir", str(tmp_path), "--labels", str(tmp_path / "none")]
    assert corrections.main(argv) == 2
    assert "error" in capsys.readouterr().err


# --- runs ---


def _run(tmp_path: Path, name: str, passed: bool, **changes: Any) -> dict[str, Any]:
    usage = {"inputTokens": 1, "outputTokens": 10, "cacheCreationInputTokens": 100}
    usage["cacheReadInputTokens"] = 9000
    trace = tmp_path / f"{name}.jsonl"
    record = {"type": "result", "modelUsage": {"m1": usage}}
    trace.write_text(json.dumps({"type": "system"}) + "\n" + json.dumps(record), encoding="utf-8")
    graders = [{"name": "g1", "passed": passed}, {"name": "g2", "passed": True}]
    run = {"passed": passed, "error": None, "tracePath": str(trace), "graders": graders}
    return {**run, **changes}


def _result(tmp_path: Path, tag: str, day: str, **changes: Any) -> dict[str, Any]:
    arms = {
        "with": [_run(tmp_path, f"{tag}w", True)],
        "without": [_run(tmp_path, f"{tag}o", False)],
    }
    case = {"dir": "evals/asks", "arms": arms, "promptMarkdown": "Do it.", "graders": []}
    return {"partial": False, "startedAt": f"{day}T00:00:00Z", "cases": [case], **changes}


def test_runs_pools_every_result_and_leaves_out_cache_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["runs", "--case", "asks"]
    for tag, day in (("a", "2026-12-28"), ("b", "2026-12-29")):
        path = tmp_path / f"{tag}.json"
        path.write_text(json.dumps(_result(tmp_path, tag, day)), encoding="utf-8")
        argv += ["--result", str(path)]
    assert corrections.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == {
        "with": {"passed": 2, "total": 2},
        "without": {"passed": 0, "total": 2},
        "graders": {"g1": {"with": 2, "without": 0}, "g2": {"with": 2, "without": 2}},
        "models": ["m1"],
        "date": "2026-12-29",
        "tokens": 444,
        "digest": digest("Do it.", []),
    }


def test_runs_counts_the_last_report_of_a_session(tmp_path: Path) -> None:
    # A session can report twice. Usage is cumulative, and a crash report has none.
    result = _result(tmp_path, "a", "2026-12-28")
    trace = Path(result["cases"][0]["arms"]["with"][0]["tracePath"])
    usage = {"inputTokens": 5, "outputTokens": 50, "cacheCreationInputTokens": 500}
    later = [{"type": "result", "modelUsage": {"m1": usage}}, {"type": "result"}]
    text = "".join("\n" + json.dumps(record) for record in later)
    trace.write_text(trace.read_text("utf-8") + text, encoding="utf-8")
    assert corrections.count_runs([result], "asks")["tokens"] == 555 + 111


def test_runs_refuses_results_that_do_not_pool(tmp_path: Path) -> None:
    first = _result(tmp_path, "a", "2026-12-28")
    other = _result(tmp_path, "b", "2026-12-28")
    other["cases"][0]["promptMarkdown"] = "Do another task."
    for second, message in ((first, "counted twice"), (other, "different tasks or graders")):
        with pytest.raises(typed_turns.CorrectionsError, match=message) as caught:
            corrections.count_runs([first, second], "asks")
        assert caught.value.code == 1


def test_runs_names_a_file_that_is_not_a_host_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "r.json"
    null_prompt = _result(tmp_path, "a", "2026-12-28")
    null_prompt["cases"][0]["promptMarkdown"] = None
    for text in ("{}", "[]", json.dumps(null_prompt)):
        path.write_text(text, encoding="utf-8")
        assert corrections.main(["runs", "--case", "asks", "--result", str(path)]) == 1
        assert "not a host result" in capsys.readouterr().err


def test_check_text_names_the_file_and_never_the_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    turn = dict[str, Any](id="c1", text="one two three four five six", before=["a b c d e f g"])
    (tmp_path / "corrections.json").write_text(json.dumps({"turns": [turn]}), encoding="utf-8")
    case = tmp_path / "case"
    (case / "graders").mkdir(parents=True)
    body = tmp_path / "body.md"
    body.write_text("My own words.", encoding="utf-8")
    argv = ["check-text", "--run-dir", str(tmp_path), str(case), str(body)]
    (case / "prompt.md").write_text("One two three four five.", encoding="utf-8")
    assert corrections.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == {"files": 2, "quotes": []}
    russian = "\u043d\u0435 \u0434\u0435\u043b\u0430\u0439 \u044d\u0442\u043e " * 2
    turn["before"].append(russian)
    (tmp_path / "corrections.json").write_text(json.dumps({"turns": [turn]}), encoding="utf-8")
    for text in ("say One, two three four five six", "x b c d e f g", russian):
        (case / "graders" / "g.md").write_text(text, encoding="utf-8")
        assert corrections.main(argv) == 1
        assert json.loads(capsys.readouterr().out)["quotes"] == [f"{case}/graders/g.md: quotes c1"]
    assert corrections.main([*argv, str(tmp_path / "missing.md")]) == 2
    body.write_text(turn["text"], encoding="utf-16")
    assert corrections.main(argv) == 2
    assert f"{body}: not UTF-8" in capsys.readouterr().err


@pytest.mark.parametrize("ascii_only", [True, False])
def test_check_text_reads_through_json_escapes(tmp_path: Path, ascii_only: bool) -> None:
    said = 'please don\u2019t stop\nthe whole batch "early" again'
    turns = {"turns": [{"id": "c1", "text": said, "before": []}]}
    (tmp_path / "corrections.json").write_text(json.dumps(turns), encoding="utf-8")
    public = tmp_path / "controls.json"
    public.write_text(json.dumps({"bad": [said]}, ensure_ascii=ascii_only), encoding="utf-8")
    assert corrections.quoted_in(tmp_path, [public])["quotes"] == [f"{public}: quotes c1"]


def test_runs_refuses_a_result_that_would_give_a_wrong_count(tmp_path: Path) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_text('{"type": "system"}\n', encoding="utf-8")
    good = _result(tmp_path, "a", "2026-12-28")
    failed = _result(tmp_path, "b", "2026-12-28")
    failed["cases"][0]["arms"]["with"] = [_run(tmp_path, "x", False, error="timeout")]
    no_trace = _result(tmp_path, "d", "2026-12-28")
    no_trace["cases"][0]["arms"]["with"] = [_run(tmp_path, "z", True, tracePath=None)]
    untraced = _result(tmp_path, "c", "2026-12-28")
    untraced["cases"][0]["arms"]["with"] = [_run(tmp_path, "y", True, tracePath=str(empty))]
    for bad, message in (
        ({**good, "partial": True}, "partial"),
        ({**good, "cases": []}, "does not hold the case"),
        (failed, "did not finish: timeout"),
        (no_trace, "with --keep-temp"),
        (untraced, "no usage"),
    ):
        with pytest.raises(typed_turns.CorrectionsError, match=message) as caught:
            corrections.count_runs([bad], "asks")
        assert caught.value.code == 1
