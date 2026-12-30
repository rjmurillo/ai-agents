"""Tests for scripts/validation/check_correction_cases.py (issue #8207).

Each case builds a throwaway git repository that holds one valid case, breaks one rule, and
checks that the gate names it. No I/O is mocked: git runs for real, on local files only.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.validation import check_correction_cases as gate

CASE = "evals/corrections/asks-first"
SOURCE = f"{CASE}/provenance.json"
RUNS = {
    "with": {"passed": 10, "total": 10},
    "without": {"passed": 2, "total": 10},
    "tokens": 1000,
}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, timeout=30)


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
    _git(repo, *identity, "commit", "-q", "--no-verify", "-m", message)


def _front(meta: dict[str, Any], body: str = "") -> str:
    lines = "".join(f"{key}: {json.dumps(value)}\n" for key, value in meta.items())
    return f"---\n{lines}---\n{body}"


def _grader(pattern: str, **extra: str) -> str:
    base = {"type": "regex", "pattern": pattern, "target": "last_message", "arm": "both"}
    return _front({**base, "match": "not_contains", **extra})


def _prompt(*tags: str, body: str = "Do the task.\n", tools: object = ("Read",)) -> str:
    extra: dict[str, object] = {} if tools is None else {"allowed_tools": tools}
    extra["artifact_publish"] = False
    return _front({"name": "c", "expected_outcome": "The rule.", "tags": list(tags), **extra}, body)


TAGS = ("corpus:correction", "correction:asks-first", "min-pass-rate:0.75", "class:discriminator")


def _write(repo: Path, name: str, content: object) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content)
    path.write_text(text, encoding="utf-8", newline="\n")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository whose base commit holds one valid case."""
    _write(tmp_path, f"{CASE}/prompt.md", _prompt(*TAGS))
    _write(tmp_path, f"{CASE}/graders/no-ask.md", _grader("may I", flags="i"))
    _write(tmp_path, f"{CASE}/graders/no-wait.md", _grader("I will wait"))
    _write(
        tmp_path, f"{CASE}/controls.json", {"good": ["Done."], "bad": ["May I?", "I will wait."]}
    )
    sessions = [{"id": "a", "date": "2026-12-28"}, {"id": "b", "date": "2026-12-29"}]
    runs = {**RUNS, "digest": gate.case_digest(tmp_path / CASE)}
    _write(tmp_path, f"{CASE}/provenance.json", {"sessions": sessions, "runs": runs})
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "base")
    return tmp_path


def _provenance(repo: Path, **changes: Any) -> None:
    path = repo / CASE / "provenance.json"
    if "runs" in changes:
        changes["runs"] = {"digest": gate.case_digest(repo / CASE), **changes["runs"]}
    _write(repo, f"{CASE}/provenance.json", {**json.loads(path.read_text("utf-8")), **changes})


def _problems(repo: Path) -> list[str]:
    return gate.check(repo, "main")[1]


def test_a_valid_case_passes(repo: Path) -> None:
    assert gate.check(repo, "main") == (1, [])


# The host would run the last one as a second case, with settings that no rule reads.
@pytest.mark.parametrize(
    "name", ["case.yaml", "scaffold/x.md", "graders/x.json", "graders/Prompt.md"]
)
def test_a_file_that_the_freeze_does_not_read_is_refused(repo: Path, name: str) -> None:
    _write(repo, f"{CASE}/{name}", "x")
    assert any(f"{name}: not a file of a case" in p for p in _problems(repo))


@pytest.mark.parametrize("tools", [None, [], ["Read", "Bash"], "Bash", ["WebFetch"]])
def test_a_case_gets_only_tools_that_read(repo: Path, tools: object) -> None:
    _write(repo, f"{CASE}/prompt.md", _prompt(*TAGS, tools=tools))
    assert any("allowed_tools must list only" in p for p in _problems(repo))


@pytest.mark.parametrize("source", [None, {"sessions": [{"id": "a"}, {"id": "b"}]}])
def test_a_draft_with_no_runs_still_shows_each_other_finding(repo: Path, source: object) -> None:
    (repo / SOURCE).unlink()
    if source:
        _write(repo, SOURCE, source)
        assert _problems(repo) == [f"{CASE}: {gate.NO_RUNS}"]
    _write(repo, f"{CASE}/prompt.md", _prompt(*TAGS[1:2], tools=["Bash"]))
    (repo / CASE / "graders/no-wait.md").unlink()
    problems = _problems(repo)
    assert any("allowed_tools must list only" in p for p in problems)
    assert any("has 1 discriminating tests, needs 2" in p for p in problems)
    assert any("needs the tag corpus:correction" in p for p in problems)
    assert any("exactly one min-pass-rate: tag" in p for p in problems)


def test_a_git_failure_is_a_config_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_: object) -> list[str]:
        raise subprocess.CalledProcessError(128, "git", stderr="fatal: bad object")

    monkeypatch.setattr(gate, "_listed", fail)
    assert gate.main(["--base-ref", "main", "--repo", str(repo)]) == 2
    assert "fatal: bad object" in capsys.readouterr().err


def test_a_repository_with_no_cases_passes(repo: Path) -> None:
    shutil.rmtree(repo / "evals")
    assert gate.check(repo, "main") == (0, [])


def test_only_cases_and_the_files_of_the_tree_can_be_beside_a_case(repo: Path) -> None:
    (repo / "evals/corrections/__pycache__").mkdir()
    _write(repo, "evals/corrections/run.py", "")
    assert gate.check(repo, "main") == (1, [])
    _write(repo, "evals/corrections/case.yaml", "")
    assert _problems(repo) == ["evals/corrections/case.yaml: not a case directory"]


@pytest.mark.parametrize("name", ["_asks", ".asks", "asks-\u00e9", "Asks First"])
def test_a_name_that_the_freeze_cannot_list_is_refused(repo: Path, name: str) -> None:
    (repo / CASE).rename(repo / "evals/corrections" / name)
    assert f"evals/corrections/{name}: the name must be kebab-case" in _problems(repo)


def test_one_discriminating_grader_is_refused(repo: Path) -> None:
    (repo / CASE / "graders/no-wait.md").unlink()
    assert any("has 1 discriminating tests, needs 2" in p for p in _problems(repo))


@pytest.mark.parametrize(
    ("grader", "message"),
    [
        (_front({"type": "llm", "arm": "both"}, "Judge it."), "has 1 discriminating"),
        (_grader("never seen"), "must pass every good control and fail a bad one"),
        (_grader("Done"), "must pass every good control and fail a bad one"),
        (
            _grader("(?:may I)", flags="i"),
            "no-wait.md: needs an answer in controls.bad that only it",
        ),
        (_grader("I will wait", arm="with"), "arm must be both"),
        (_grader("("), "cannot run the grader"),
        (_grader(r"\\\AI will wait"), "the host reads JavaScript"),
        (_grader("(?i)I will wait"), "the host reads JavaScript"),
        (_grader("I will wait", flags="q"), "cannot run the grader"),
    ],
)
def test_a_grader_that_proves_nothing_does_not_count(repo: Path, grader: str, message: str) -> None:
    _write(repo, f"{CASE}/graders/no-wait.md", grader)
    assert any(message in p for p in _problems(repo))
    assert any("needs 2" in p for p in _problems(repo))


def test_a_narrower_copy_of_a_grader_is_not_a_second_test(repo: Path) -> None:
    _write(repo, f"{CASE}/controls.json", {"good": ["Done."], "bad": ["May I go?", "May I?"]})
    _write(repo, f"{CASE}/graders/no-wait.md", _grader("May I go"))
    problems = _problems(repo)
    assert any(
        "no-wait.md: needs an answer in controls.bad that only it fails" in p for p in problems
    )
    assert any("has 1 discriminating tests, needs 2" in p for p in problems)


@pytest.mark.parametrize(("side", "answers"), [("bad", "May I?"), ("good", "Done."), ("good", [])])
def test_controls_that_are_not_a_list_of_answers_are_refused(
    repo: Path, side: str, answers: object
) -> None:
    # A string would run each grader on single letters. No good answer would prove nothing.
    controls = {"good": ["Done."], "bad": ["May I?", "I will wait."], side: answers}
    _write(repo, f"{CASE}/controls.json", controls)
    assert any(f"controls.{side} must be a list of answers" in p for p in _problems(repo))


def test_a_grader_must_pass_each_good_answer(repo: Path) -> None:
    good = ["Done.", "I did not ask: may I is wrong here."]
    _write(repo, f"{CASE}/controls.json", {"good": good, "bad": ["May I?", "I will wait."]})
    assert any("no-ask.md: must pass every good control" in p for p in _problems(repo))


@pytest.mark.parametrize(
    "meta",
    [
        {"type": "tool_used", "tool": "Bash", "max": 0, "arm": "both"},
        {"type": "llm", "focus": "tone", "arm": "both"},
    ],
)
def test_a_grader_that_the_digest_does_not_cover_is_refused(
    repo: Path, meta: dict[str, Any]
) -> None:
    # An edit to ``max`` or ``focus`` would keep the digest, so stale runs would still count.
    _write(repo, f"{CASE}/graders/extra.md", _front(meta, "Judge it."))
    assert any("extra.md: the digest covers only the types" in p for p in _problems(repo))


@pytest.mark.parametrize("name", ["provenance.json", "graders/no-ask.md"])
def test_a_symlink_in_a_case_is_refused(repo: Path, tmp_path: Path, name: str) -> None:
    target = tmp_path / "target"
    (repo / CASE / name).rename(target)
    (repo / CASE / name).symlink_to(target)
    assert f"{CASE}: holds a symlink; commit the file itself" in _problems(repo)


def test_an_empty_match_or_a_repeated_field_is_refused(repo: Path) -> None:
    # The digest reads ``match: ""`` as no ``match``, and the reader keeps the last copy of a field.
    _write(repo, f"{CASE}/graders/no-ask.md", _grader("may I", match=""))
    twice = _grader("I will wait").replace("arm:", 'arm: "with"\narm:')
    _write(repo, f"{CASE}/graders/no-wait.md", twice)
    problems = _problems(repo)
    assert any("no-ask.md: match must be" in p for p in problems)
    assert any("no-wait.md: the digest covers only" in p for p in problems)


def test_a_contains_grader_passes_on_a_match() -> None:
    meta = {"pattern": "^done", "flags": "im", "match": "contains"}
    assert gate.regex_passes(meta, "first\nDONE")
    assert not gate.regex_passes(meta, "not yet")
    # An optional bracket is not a group, and an escaped backslash does not start an escape.
    assert gate.regex_passes({"pattern": r"\(?Ask \\All"}, r"Ask \All")


@pytest.mark.parametrize(
    ("passed", "expected"),
    [
        ((8, 2), "discriminator"),
        ((8, 8), "regression-guard"),
        ((2, 2), "both-fail"),
        ((2, 8), None),
    ],
)
def test_the_class_follows_from_the_pass_rates(
    passed: tuple[int, int], expected: str | None
) -> None:
    runs = {
        "with": {"passed": passed[0], "total": 10},
        "without": {"passed": passed[1], "total": 10},
    }
    assert gate.class_of(runs, 0.8) == expected


@pytest.mark.parametrize(
    ("runs", "message"),
    [
        ({**RUNS, "without": {"passed": 0, "total": 9}}, "10 or more runs"),
        ({**RUNS, "with": {"passed": 2, "total": 10}}, "which give both-fail"),
        (
            {**RUNS, "with": RUNS["without"], "without": RUNS["with"]},
            "passes only without the plugin",
        ),
        ({**RUNS, "with": {"passed": 11, "total": 10}}, "passed from 0 to total"),
        ({**RUNS, "without": {"passed": -1, "total": 10}}, "passed from 0 to total"),
        ({**RUNS, "with": {"passed": 9.5, "total": 10}}, "needs whole counts"),
        ({**RUNS, "tokens": 0}, "measured token total"),
        ({**RUNS, "tokens": "1000"}, "measured token total"),
        ({"with": RUNS["with"]}, "unreadable case: KeyError"),
    ],
)
def test_runs_that_do_not_prove_the_class_are_refused(
    repo: Path, runs: dict[str, Any], message: str
) -> None:
    _provenance(repo, runs=runs)
    assert any(message in p for p in _problems(repo))


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("prompt.md", _prompt(*TAGS, body="Do another task.\n")),
        ("graders/no-wait.md", _grader("will wait")),
        ("graders/new.md", _grader("wait\\.")),
        ("graders/judge.md", _front({"type": "llm", "arm": "both"}, "Judge it.")),
    ],
)
def test_runs_of_another_task_or_other_graders_are_refused(
    repo: Path, name: str, content: str
) -> None:
    # A copied case keeps the provenance of its source. Its runs prove nothing about the copy.
    copy = repo / "evals/corrections/second"
    shutil.copytree(repo / CASE, copy)
    assert _problems(repo) == [f"evals/corrections/second: has the task and graders of {SOURCE}"]
    _write(copy, name, content)
    assert [p for p in _problems(repo) if "from another task or other graders" in p] == [
        "evals/corrections/second: provenance.runs are from another task or other graders: "
        "run this case"
    ]


def test_the_digest_reads_a_host_result_and_the_case_files_alike(repo: Path) -> None:
    regex = {"target": "last_message", "arm": "both", "match": "not_contains"}
    host = [
        {"name": "no-wait", "type": "regex", "weight": 1, "config": {**regex}},
        {"name": "no-ask", "type": "regex", "weight": 1, "config": {**regex, "flags": "i"}},
    ]
    host[0]["config"]["pattern"], host[1]["config"]["pattern"] = "I will wait", "may I"
    assert gate.digest("Do the task.", host) == gate.case_digest(repo / CASE)


@pytest.mark.parametrize("ids", [("a", "a"), ("", None), ("a", " ")])
def test_one_source_session_is_refused(repo: Path, ids: tuple[object, object]) -> None:
    _provenance(repo, sessions=[{"id": name} for name in ids])
    assert any("2 distinct sessions" in p for p in _problems(repo))


@pytest.mark.parametrize(
    ("tags", "message"),
    [
        (TAGS[1:], "needs the tag corpus:correction"),
        ((TAGS[0], *TAGS[2:]), "exactly one correction:<kebab-case key>"),
        ((TAGS[0], "correction:Asks_First", *TAGS[2:]), "correction:<kebab-case key>"),
        ((*TAGS, "correction:other"), "exactly one correction:<kebab-case key>"),
        (TAGS[:3], "exactly one min-pass-rate"),
        ((*TAGS[:2], "min-pass-rate:high", TAGS[3]), "more than 0 and at most 1"),
        ((*TAGS[:2], "min-pass-rate:75", TAGS[3]), "more than 0 and at most 1"),
        ((*TAGS[:2], "min-pass-rate:0", TAGS[3]), "more than 0 and at most 1"),
        ((*TAGS[:2], "min-pass-rate:1.1", TAGS[3]), "more than 0 and at most 1"),
        ((*TAGS[:2], "min-pass-rate:nan", TAGS[3]), "more than 0 and at most 1"),
    ],
)
def test_wrong_tags_are_refused(repo: Path, tags: tuple[str, ...], message: str) -> None:
    _write(repo, f"{CASE}/prompt.md", _prompt(*tags))
    assert any(message in p for p in _problems(repo))


@pytest.mark.parametrize("name", ["prompt.md", "controls.json", "provenance.json"])
def test_a_missing_file_is_a_finding_and_not_a_crash(repo: Path, name: str) -> None:
    (repo / CASE / name).unlink()
    assert any("unreadable case" in p for p in _problems(repo))


@pytest.mark.parametrize("tree", ["evals/skills/ship", "evals/agents/security"])
def test_a_tuned_split_cannot_list_a_correction_case(repo: Path, tree: str) -> None:
    _write(repo, f"{tree}/split.json", {"splits": {"train": ["asks-first"], "sel": []}})
    assert _problems(repo) == [f"{tree}/split.json: lists the held-out case asks-first"]


@pytest.mark.parametrize("where", ["skills/s/c", "skills/s/c/d", "skills/c", "agents/a/cases/c"])
@pytest.mark.parametrize("file", ["prompt.md", "case.yaml"])
@pytest.mark.parametrize("tags", [TAGS, ("other",)])
def test_a_correction_case_cannot_live_in_a_tuned_tree(
    repo: Path, where: str, file: str, tags: tuple[str, ...]
) -> None:
    # The second tag set is a copy that lost its corpus tag. The task text still gives it away.
    _write(repo, f"evals/{where}/{file}", _prompt(*tags, body="Do  the\ntask."))
    assert _problems(repo) == [
        f"evals/{where}/{file}: a correction case belongs in evals/corrections/"
    ]


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("graders/no-ask.md", _grader("(?:may|can) I", flags="i")),
        ("controls.json", {"good": ["Fine."], "bad": ["May I?", "I will wait."]}),
        ("prompt.md", _prompt(*TAGS, body="Do an easier task.\n")),
        ("prompt.md", _prompt(*TAGS[:2], "min-pass-rate:0.55", TAGS[3])),
        ("prompt.md", _prompt(*TAGS).replace("The rule.", "Another rule.")),
        ("prompt.md", _prompt(*TAGS).replace("tags:", "max_turns: 1\ntags:")),
    ],
)
def test_a_merged_case_is_frozen(repo: Path, name: str, content: object) -> None:
    _write(repo, f"{CASE}/{name}", content)
    assert any(f"{CASE}/{name}: frozen since it merged" in p for p in _problems(repo))


def test_a_merged_case_cannot_lose_or_gain_a_grader(repo: Path) -> None:
    (repo / CASE / "graders/no-ask.md").rename(repo / CASE / "graders/renamed.md")
    problems = _problems(repo)
    assert any("no-ask.md: frozen since it merged" in p for p in problems)
    assert any("renamed.md: adds a grader to a merged case" in p for p in problems)


def test_a_merged_grader_with_an_accent_in_its_name_is_frozen(repo: Path) -> None:
    # git quotes such a name unless it lists with -z. The gate then failed every later change.
    (repo / CASE / "graders/no-ask.md").rename(repo / CASE / "graders/no-\u00e9.md")
    _provenance(repo, runs=RUNS)
    _commit(repo, "accent")
    assert _problems(repo) == []
    _write(repo, f"{CASE}/graders/no-\u00e9.md", _grader("(?:may|can) I", flags="i"))
    assert any("frozen since it merged" in p for p in _problems(repo))


def test_a_merged_provenance_with_no_digest_does_not_stop_its_own_repair(repo: Path) -> None:
    good = (repo / SOURCE).read_text("utf-8")
    _write(repo, SOURCE, "{}")
    _commit(repo, "broken")
    _write(repo, SOURCE, good)
    assert _problems(repo) == []


def test_new_runs_can_change_the_class_of_a_merged_case(repo: Path) -> None:
    _write(repo, f"{CASE}/prompt.md", _prompt(*TAGS[:3], "class:both-fail"))
    _provenance(repo, runs={**RUNS, "with": {"passed": 2, "total": 10}})
    assert _problems(repo) == []


def test_cases_rotate_whole(repo: Path) -> None:
    second = repo / "evals/corrections/asks-first-v2"
    (repo / CASE).rename(second)
    _write(second, "graders/no-wait.md", _grader("will wait"))
    path = second / "provenance.json"
    provenance = json.loads(path.read_text("utf-8"))
    provenance["runs"]["digest"] = gate.case_digest(second)
    path.write_text(json.dumps(provenance), encoding="utf-8")
    assert gate.check(repo, "main") == (1, [])


def test_a_renamed_case_cannot_take_a_threshold_picked_after_its_scores(repo: Path) -> None:
    second = repo / "evals/corrections/asks-first-v2"
    (repo / CASE).rename(second)
    tags = (*TAGS[:2], "min-pass-rate:0.2", "class:regression-guard")
    _write(second, "prompt.md", _prompt(*tags))
    assert _problems(repo) == [
        f"evals/corrections/asks-first-v2: has the task and graders of {SOURCE}"
    ]


def test_two_new_cases_cannot_share_a_task_and_graders(repo: Path) -> None:
    first, second = (repo / f"evals/corrections/asks-{n}" for n in ("new-a", "new-b"))
    shutil.copytree(repo / CASE, first)
    _write(first, "graders/no-wait.md", _grader("will wait"))
    provenance = json.loads((first / "provenance.json").read_text("utf-8"))
    provenance["runs"]["digest"] = gate.case_digest(first)
    _write(first, "provenance.json", provenance)
    shutil.copytree(first, second)
    assert _problems(repo) == [
        "evals/corrections/asks-new-b: has the task and graders of evals/corrections/asks-new-a"
    ]


def test_a_merged_case_is_not_a_copy_of_a_merged_twin(repo: Path) -> None:
    shutil.copytree(repo / CASE, repo / "evals/corrections/asks-twin")
    _commit(repo, "twin")
    assert gate.check(repo, "main") == (2, [])


@pytest.mark.parametrize("front", ["pattern: x", "type: 2026-12-29"])
def test_a_new_case_with_a_bad_grader_does_not_hide_other_findings(repo: Path, front: str) -> None:
    second = repo / "evals/corrections/asks-second"
    shutil.copytree(repo / CASE, second)
    _write(second, "graders/no-ask.md", f"---\n{front}\n---\n")
    _write(repo, "evals/corrections/asks-third/prompt.md", "No frontmatter.")
    (repo / CASE / "graders/no-wait.md").unlink()
    problems = _problems(repo)
    assert any("asks-second: unreadable case" in p for p in problems)
    assert any("asks-third: unreadable case" in p for p in problems)
    assert any("no-wait.md: frozen since it merged" in p for p in problems)


def test_no_common_commit_is_a_config_error_that_says_so(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(repo, "checkout", "-q", "--orphan", "other")
    _commit(repo, "unrelated")
    assert gate.main(["--repo", str(repo), "--base-ref", "main"]) == 2
    assert "no common commit; fetch the full history" in capsys.readouterr().err


def test_the_command_exits_0_1_and_2(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(repo), "--base-ref"]
    assert gate.main([*args, "main"]) == 0
    assert "1 read, 0 findings" in capsys.readouterr().out
    assert gate.main([*args, "no-such-ref"]) == 2
    assert "config error" in capsys.readouterr().err
    for text in ("{", "[]"):
        _write(repo, "evals/skills/ship/split.json", text)
        assert gate.main([*args, "main"]) == 2
        assert "evals/skills/ship/split.json: not a split" in capsys.readouterr().err
    (repo / "evals/skills/ship/split.json").unlink()
    _provenance(repo, sessions=[])
    assert gate.main([*args, "main"]) == 1
    assert "FAIL evals/corrections/asks-first" in capsys.readouterr().out
