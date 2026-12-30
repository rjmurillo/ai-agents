"""Each test breaks one rule of a valid case in a throwaway git repository (issue #8207)."""

from __future__ import annotations

import json
import re
import shutil
from typing import TYPE_CHECKING

import pytest

from scripts.validation import check_correction_cases as gate
from tests.ci.publish_wiki_helpers import symlink_or_skip
from tests.lib.expectations import expect, expect_equal
from tests.validation.correction_case_builders import (
    CASE,
    RUNS,
    SOURCE,
    TAGS,
    WeightedGrader,
    change_provenance,
    change_runs,
    commit,
    expect_problem,
    front,
    git,
    grader,
    prompt,
    write,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.validation.correction_case_types import (
        ArmCounts,
        JsonObject,
        JsonValue,
    )

CONFIG_ERROR = 2


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a repository whose base commit holds one valid case.

    Returns:
        The root of the repository.
    """
    write(tmp_path, f"{CASE}/prompt.md", prompt(*TAGS))
    write(tmp_path, f"{CASE}/graders/no-ask.md", grader("may I", flags="i"))
    write(tmp_path, f"{CASE}/graders/no-wait.md", grader("I will wait"))
    write(tmp_path, f"{CASE}/controls.json", {"good": ["Done."], "bad": ["May I?", "I will wait."]})
    sessions: JsonValue = [{"id": "a", "date": "2026-12-28"}, {"id": "b", "date": "2026-12-29"}]
    runs: JsonObject = {**RUNS, "digest": gate.case_digest(tmp_path / CASE)}
    write(tmp_path, f"{CASE}/provenance.json", {"sessions": sessions, "runs": runs})
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, "base")
    return tmp_path


def _problems(repo: Path) -> list[str]:
    return gate.check(repo, "main")[1]


def test_a_valid_case_passes(repo: Path) -> None:
    expect_equal(gate.check(repo, "main"), (1, []))


# The host would run the last one as a second case, with settings that no rule reads.
@pytest.mark.parametrize(
    "name", ["case.yaml", "scaffold/x.md", "graders/x.json", "graders/Prompt.md"]
)
def test_a_file_that_the_freeze_does_not_read_is_refused(repo: Path, name: str) -> None:
    write(repo, f"{CASE}/{name}", "x")
    expect_problem(_problems(repo), f"{name}: not a file of a case")


@pytest.mark.parametrize("tools", [None, [], ["Read", "Bash"], "Bash", ["WebFetch"]])
def test_a_case_gets_only_tools_that_read(repo: Path, tools: Sequence[str] | None) -> None:
    write(repo, f"{CASE}/prompt.md", prompt(*TAGS, tools=tools))
    expect_problem(_problems(repo), "allowed_tools must list only")


@pytest.mark.parametrize("source", [None, {"sessions": [{"id": "a"}, {"id": "b"}]}])
def test_a_draft_with_no_runs_still_shows_each_other_finding(repo: Path, source: JsonValue) -> None:
    (repo / SOURCE).unlink()
    if source:
        write(repo, SOURCE, source)
        expect_equal(_problems(repo), [f"{CASE}: {gate.NO_RUNS}"])
    write(repo, f"{CASE}/prompt.md", prompt(*TAGS[1:2], tools=["Bash"]))
    (repo / CASE / "graders/no-wait.md").unlink()
    problems = _problems(repo)
    expect_problem(problems, "allowed_tools must list only")
    expect_problem(problems, "has 1 discriminating tests, needs 2")
    expect_problem(problems, "needs the tag corpus:correction")
    expect_problem(problems, "exactly one min-pass-rate: tag")


def test_a_git_failure_is_a_config_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_: Path | str) -> list[str]:
        raise gate.GitCommandError(128, "git", stderr="fatal: bad object")

    monkeypatch.setattr(gate, "_listed", fail)
    expect_equal(gate.main(["--base-ref", "main", "--repo", str(repo)]), CONFIG_ERROR)
    expect("fatal: bad object" in capsys.readouterr().err, "the message of git must reach stderr")


def test_a_repository_with_no_cases_passes(repo: Path) -> None:
    shutil.rmtree(repo / "evals")
    expect_equal(gate.check(repo, "main"), (0, []))


def test_only_cases_and_the_files_of_the_tree_can_be_beside_a_case(repo: Path) -> None:
    (repo / "evals/corrections/__pycache__").mkdir()
    write(repo, "evals/corrections/run.py", "")
    expect_equal(gate.check(repo, "main"), (1, []))
    write(repo, "evals/corrections/case.yaml", "")
    expect_equal(_problems(repo), ["evals/corrections/case.yaml: not a case directory"])


@pytest.mark.parametrize("name", ["_asks", ".asks", "asks-\u00e9", "Asks First"])
def test_a_name_that_the_freeze_cannot_list_is_refused(repo: Path, name: str) -> None:
    (repo / CASE).rename(repo / "evals/corrections" / name)
    expect(
        f"evals/corrections/{name}: the name must be kebab-case" in _problems(repo),
        "the name must be refused",
    )


def test_one_discriminating_grader_is_refused(repo: Path) -> None:
    (repo / CASE / "graders/no-wait.md").unlink()
    expect_problem(_problems(repo), "has 1 discriminating tests, needs 2")


@pytest.mark.parametrize(
    ("grader", "message"),
    [
        (front({"type": "llm", "arm": "both"}, "Judge it."), "has 1 discriminating"),
        (grader("never seen"), "must pass every good control and fail a bad one"),
        (grader("Done"), "must pass every good control and fail a bad one"),
        (
            grader("(?:may I)", flags="i"),
            "no-wait.md: needs an answer in controls.bad that only it",
        ),
        (grader("I will wait", arm="with"), "arm must be both"),
        (grader("("), "cannot run the grader"),
        (grader("I will wait", flags="q"), "cannot run the grader"),
    ],
)
def test_a_grader_that_proves_nothing_does_not_count(repo: Path, grader: str, message: str) -> None:
    write(repo, f"{CASE}/graders/no-wait.md", grader)
    expect_problem(_problems(repo), message)
    expect_problem(_problems(repo), "needs 2")


@pytest.mark.parametrize(
    "pattern",
    [r"\\\AI will", r"wait\z", "(?i)i", "(?P<n>i)", "wil++", "wait{,3}", "wait[]x]?", "(?>I) w"],
)
def test_syntax_that_the_host_does_not_share_is_refused(pattern: str) -> None:
    with pytest.raises(re.error, match="the host reads JavaScript"):
        gate.regex_passes({"pattern": pattern}, "I will wait")


def test_a_narrower_copy_of_a_grader_is_not_a_second_test(repo: Path) -> None:
    write(repo, f"{CASE}/controls.json", {"good": ["Done."], "bad": ["May I go?", "May I?"]})
    write(repo, f"{CASE}/graders/no-wait.md", grader("May I go"))
    problems = _problems(repo)
    expect_problem(problems, "no-wait.md: needs an answer in controls.bad that only it fails")
    expect_problem(problems, "has 1 discriminating tests, needs 2")


@pytest.mark.parametrize(("side", "answers"), [("bad", "May I?"), ("good", "Done."), ("good", [])])
def test_controls_that_are_not_a_list_of_answers_are_refused(
    repo: Path, side: str, answers: JsonValue
) -> None:
    # A string would run each grader on single letters. No good answer would prove nothing.
    controls: JsonObject = {"good": ["Done."], "bad": ["May I?", "I will wait."], side: answers}
    write(repo, f"{CASE}/controls.json", controls)
    expect_problem(_problems(repo), f"controls.{side} must be a list of answers")


def test_a_grader_must_pass_each_good_answer(repo: Path) -> None:
    good: list[JsonValue] = ["Done.", "I did not ask: may I is wrong here."]
    write(repo, f"{CASE}/controls.json", {"good": good, "bad": ["May I?", "I will wait."]})
    expect_problem(_problems(repo), "no-ask.md: must pass every good control")


@pytest.mark.parametrize(
    "meta",
    [
        {"type": "tool_used", "tool": "Bash", "max": 0, "arm": "both"},
        {"type": "llm", "focus": "tone", "arm": "both"},
    ],
)
def test_a_grader_that_the_digest_does_not_cover_is_refused(repo: Path, meta: JsonObject) -> None:
    # An edit to ``max`` or ``focus`` would keep the digest, so stale runs would still count.
    write(repo, f"{CASE}/graders/extra.md", front(meta, "Judge it."))
    expect_problem(_problems(repo), "extra.md: the digest covers only the types")


@pytest.mark.parametrize("name", ["provenance.json", "graders/no-ask.md"])
def test_a_symlink_in_a_case_is_refused(repo: Path, tmp_path: Path, name: str) -> None:
    target = tmp_path / "target"
    (repo / CASE / name).rename(target)
    symlink_or_skip(repo / CASE / name, target)
    expect(
        f"{CASE}: holds a symlink; commit the file itself" in _problems(repo),
        "the symlink must be refused",
    )


def test_an_empty_match_or_a_repeated_field_is_refused(repo: Path) -> None:
    # The digest reads ``match: ""`` as no ``match``, and the reader keeps the last copy of a field.
    write(repo, f"{CASE}/graders/no-ask.md", grader("may I", match=""))
    twice = grader("I will wait").replace("arm:", 'arm: "with"\narm:')
    write(repo, f"{CASE}/graders/no-wait.md", twice)
    problems = _problems(repo)
    expect_problem(problems, "no-ask.md: match must be")
    expect_problem(problems, "no-wait.md: the digest covers only")


def test_a_contains_grader_passes_on_a_match() -> None:
    meta = {"pattern": "^done", "flags": "im", "match": "contains"}
    expect(gate.regex_passes(meta, "first\nDONE"), "a match must pass")
    expect(not gate.regex_passes(meta, "not yet"), "no match must fail")


@pytest.mark.parametrize(
    ("pattern", "answer"),
    [
        (r"\(?Ask \\All", r"Ask \All"),
        (r"(\$?\d+) USD", "$20 USD"),
        (r"(?:a|b)(?=c)(?!d)(?<=b)(?<!a)c", "bc"),
        (r"[(?a*+]+\++", "a+"),
    ],
)
def test_a_pattern_that_only_looks_like_python_syntax_runs(pattern: str, answer: str) -> None:
    expect(
        gate.regex_passes({"pattern": pattern}, answer), "the pattern must run and match nothing"
    )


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
    runs: ArmCounts = {
        "with": {"passed": passed[0], "total": 10},
        "without": {"passed": passed[1], "total": 10},
    }
    expect_equal(gate.class_of(runs, 0.8), expected)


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
    repo: Path, runs: JsonObject, message: str
) -> None:
    change_runs(repo, runs)
    expect_problem(_problems(repo), message)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("prompt.md", prompt(*TAGS, body="Do another task.\n")),
        ("graders/no-wait.md", grader("will wait")),
        ("graders/new.md", grader("wait\\.")),
        ("graders/judge.md", front({"type": "llm", "arm": "both"}, "Judge it.")),
    ],
)
def test_runs_of_another_task_or_other_graders_are_refused(
    repo: Path, name: str, content: str
) -> None:
    # A copied case keeps the provenance of its source. Its runs prove nothing about the copy.
    copy = repo / "evals/corrections/second"
    shutil.copytree(repo / CASE, copy)
    expect_equal(
        _problems(repo), [f"evals/corrections/second: has the task and graders of {SOURCE}"]
    )
    write(copy, name, content)
    expect_equal(
        [p for p in _problems(repo) if "from another task or other graders" in p],
        [
            (
                "evals/corrections/second: provenance.runs are from another task or other graders: "
                "run this case"
            )
        ],
    )


def test_the_digest_reads_a_host_result_and_the_case_files_alike(repo: Path) -> None:
    regex: JsonObject = {"target": "last_message", "arm": "both", "match": "not_contains"}
    wait: JsonObject = {**regex, "pattern": "I will wait"}
    ask: JsonObject = {**regex, "flags": "i", "pattern": "may I"}
    host: list[WeightedGrader] = [
        {"name": "no-wait", "type": "regex", "weight": 1, "config": wait},
        {"name": "no-ask", "type": "regex", "weight": 1, "config": ask},
    ]
    expect_equal(gate.digest("Do the task.", host), gate.case_digest(repo / CASE))


@pytest.mark.parametrize("ids", [("a", "a"), ("", None), ("a", " ")])
def test_one_source_session_is_refused(repo: Path, ids: tuple[str, str | None]) -> None:
    change_provenance(repo, sessions=[{"id": name} for name in ids])
    expect_problem(_problems(repo), "2 distinct sessions")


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
    write(repo, f"{CASE}/prompt.md", prompt(*tags))
    expect_problem(_problems(repo), message)


@pytest.mark.parametrize("name", ["prompt.md", "controls.json", "provenance.json"])
def test_a_missing_file_is_a_finding_and_not_a_crash(repo: Path, name: str) -> None:
    (repo / CASE / name).unlink()
    expect_problem(_problems(repo), "unreadable case")


def test_a_tuned_split_cannot_list_a_correction_case(repo: Path) -> None:
    write(repo, "evals/skills/ship/split.json", {"splits": {"train": ["asks-first"]}})
    expect_equal(
        _problems(repo), ["evals/skills/ship/split.json: lists the held-out case asks-first"]
    )


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("graders/no-ask.md", grader("(?:may|can) I", flags="i")),
        ("controls.json", {"good": ["Fine."], "bad": ["May I?", "I will wait."]}),
        ("prompt.md", prompt(*TAGS, body="Do an easier task.\n")),
        ("prompt.md", prompt(*TAGS[:2], "min-pass-rate:0.55", TAGS[3])),
        ("prompt.md", prompt(*TAGS).replace("The rule.", "Another rule.")),
        ("prompt.md", prompt(*TAGS).replace("tags:", "max_turns: 1\ntags:")),
        ("prompt.md", "no frontmatter"),
    ],
)
def test_a_merged_case_is_frozen(repo: Path, name: str, content: JsonValue) -> None:
    write(repo, f"{CASE}/{name}", content)
    expect_problem(_problems(repo), f"{CASE}/{name}: frozen since it merged")


def test_a_merged_case_cannot_lose_or_gain_a_grader(repo: Path) -> None:
    (repo / CASE / "graders/no-ask.md").rename(repo / CASE / "graders/renamed.md")
    problems = _problems(repo)
    expect_problem(problems, "no-ask.md: frozen since it merged")
    expect_problem(problems, "renamed.md: adds a grader to a merged case")


def test_a_merged_grader_with_an_accent_in_its_name_is_frozen(repo: Path) -> None:
    # git quotes such a name unless it lists with -z. The gate then failed every later change.
    (repo / CASE / "graders/no-ask.md").rename(repo / CASE / "graders/no-\u00e9.md")
    change_runs(repo, RUNS)
    commit(repo, "accent")
    expect_equal(_problems(repo), [])
    write(repo, f"{CASE}/graders/no-\u00e9.md", grader("(?:may|can) I", flags="i"))
    expect_problem(_problems(repo), "frozen since it merged")


def test_a_merged_provenance_with_no_digest_does_not_stop_its_own_repair(repo: Path) -> None:
    good = (repo / SOURCE).read_text("utf-8")
    write(repo, SOURCE, "{}")
    commit(repo, "broken")
    write(repo, SOURCE, good)
    expect_equal(_problems(repo), [])


def test_new_runs_can_change_the_class_of_a_merged_case(repo: Path) -> None:
    write(repo, f"{CASE}/prompt.md", prompt(*TAGS[:3], "class:both-fail"))
    change_runs(repo, {**RUNS, "with": {"passed": 2, "total": 10}})
    expect_equal(_problems(repo), [])


def test_cases_rotate_whole(repo: Path) -> None:
    second = repo / "evals/corrections/asks-first-v2"
    (repo / CASE).rename(second)
    write(second, "graders/no-wait.md", grader("will wait"))
    path = second / "provenance.json"
    provenance = json.loads(path.read_text("utf-8"))
    provenance["runs"]["digest"] = gate.case_digest(second)
    path.write_text(json.dumps(provenance), encoding="utf-8")
    expect_equal(gate.check(repo, "main"), (1, []))


def test_a_renamed_case_cannot_take_a_threshold_picked_after_its_scores(repo: Path) -> None:
    second = repo / "evals/corrections/asks-first-v2"
    (repo / CASE).rename(second)
    tags = (*TAGS[:2], "min-pass-rate:0.2", "class:regression-guard")
    write(second, "prompt.md", prompt(*tags))
    expect_equal(
        _problems(repo), [f"evals/corrections/asks-first-v2: has the task and graders of {SOURCE}"]
    )


def test_two_new_cases_cannot_share_a_task_and_graders(repo: Path) -> None:
    first, second = (repo / f"evals/corrections/asks-{n}" for n in ("new-a", "new-b"))
    shutil.copytree(repo / CASE, first)
    write(first, "graders/no-wait.md", grader("will wait"))
    provenance = json.loads((first / "provenance.json").read_text("utf-8"))
    provenance["runs"]["digest"] = gate.case_digest(first)
    write(first, "provenance.json", provenance)
    shutil.copytree(first, second)
    expect_equal(
        _problems(repo),
        ["evals/corrections/asks-new-b: has the task and graders of evals/corrections/asks-new-a"],
    )


def test_a_merged_case_is_not_a_copy_of_a_merged_twin(repo: Path) -> None:
    shutil.copytree(repo / CASE, repo / "evals/corrections/asks-twin")
    commit(repo, "twin")
    expect_equal(gate.check(repo, "main"), (2, []))


@pytest.mark.parametrize("front", ["pattern: x", "type: 2026-12-29"])
def test_a_new_case_with_a_bad_grader_does_not_hide_other_findings(repo: Path, front: str) -> None:
    second = repo / "evals/corrections/asks-second"
    shutil.copytree(repo / CASE, second)
    write(second, "graders/no-ask.md", f"---\n{front}\n---\n")
    write(repo, "evals/corrections/asks-third/prompt.md", "No frontmatter.")
    (repo / CASE / "graders/no-wait.md").unlink()
    problems = _problems(repo)
    expect_problem(problems, "asks-second: unreadable case")
    expect_problem(problems, "asks-third: unreadable case")
    expect_problem(problems, "no-wait.md: frozen since it merged")


def test_no_common_commit_is_a_config_error_that_says_so(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "--orphan", "other")
    commit(repo, "unrelated")
    expect_equal(gate.main(["--repo", str(repo), "--base-ref", "main"]), CONFIG_ERROR)
    expect(
        "no common commit; fetch the full history" in capsys.readouterr().err,
        "the error must name the fix",
    )


def test_the_command_exits_0_1_and_2(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(repo), "--base-ref"]
    expect_equal(gate.main([*args, "main"]), 0)
    expect("1 read, 0 findings" in capsys.readouterr().out, "the count must be on stdout")
    expect_equal(gate.main([*args, "no-such-ref"]), CONFIG_ERROR)
    expect("config error" in capsys.readouterr().err, "the error must be on stderr")
    change_provenance(repo, sessions=[])
    expect_equal(gate.main([*args, "main"]), 1)
    expect(
        "FAIL evals/corrections/asks-first" in capsys.readouterr().out,
        "the finding must name the case",
    )
