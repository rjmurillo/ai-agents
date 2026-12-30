"""`evals/corrections/run.py`: it stages only the correction cases, without the answers.

The dry run builds the real scratch root from this repository and starts no model.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from scripts.validation.check_correction_cases import unsafe
from scripts.validation.subprocess_runner import run_subprocess
from tests.ci.publish_wiki_helpers import symlink_or_skip
from tests.lib.expectations import expect, expect_equal

# mypy also gets run.py as a file, and an import statement would give it a second module name.
run = importlib.import_module("evals.corrections.run")
REPO = Path(__file__).resolve().parents[2]
CONFIG_ERROR = 2

PROMPT = '---\ntags: []\nallowed_tools: ["Read"]\nartifact_publish: false\n---\nTask.\n'
OPTIONS = ["--max-cost-usd", "1", "--judge-model", "j", "--stage", "0", "--kind", "baseline"]


def _case(cases: Path, name: str, prompt: str = PROMPT) -> None:
    (cases / name / "graders").mkdir(parents=True)
    for file, text in (
        ("graders/g.md", '---\ntype: "llm"\n---\nJudge it.\n'),
        ("controls.json", "{}"),
        ("provenance.json", "{}"),
        ("prompt.md", prompt),
    ):
        (cases / name / file).write_text(text, encoding="utf-8", newline="\n")


def test_a_dry_run_stages_the_correction_cases_without_their_controls(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _case(tmp_path / "cases", "asks-first")
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    expect_equal(run.main(argv, tmp_path / "cases"), 0)
    evals = tmp_path / "work/root/evals"
    staged = sorted(p.relative_to(evals).as_posix() for p in evals.rglob("*") if p.is_file())
    expect_equal(staged, ["asks-first/graders/g.md", "asks-first/prompt.md"])
    expect(
        "claude plugin eval" in capsys.readouterr().out, "the dry run must print the host command"
    )
    expect_equal(
        run.main([*argv[2:], "--out", str(REPO / "evals/x")], tmp_path / "cases"), CONFIG_ERROR
    )


@pytest.mark.parametrize("only", [[], ["--only", "draft"]])
def test_an_unsafe_draft_stops_before_the_host_starts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], only: list[str]
) -> None:
    cases = tmp_path / "cases"
    _case(cases, "asks-first")
    _case(cases, "draft", PROMPT.replace("Read", "Bash"))
    out = tmp_path / "work"
    expect_equal(run.main(["--out", str(out), *OPTIONS, *only, "--dry-run"], cases), CONFIG_ERROR)
    expect(
        "draft: allowed_tools must list only" in capsys.readouterr().err,
        "the error must name the draft and the rule",
    )
    expect(not out.exists(), "the work directory must not exist")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("artifact_publish: false", "artifact_publish: true"),
        ("artifact_publish: false\n", ""),
        ("tags: []", 'tags: []\nappend_system_prompt: "x"'),
        ("allowed_tools:", 'allowed_tools: ["Bash"]\nallowed_tools:'),
        # The host can end a line at these, and read a key that the gate does not see.
        ("tags: []", 'description: "x\u2028allowed_tools: [Bash]"'),
        ("Task.", "The\rtask."),
    ],
)
def test_a_prompt_cannot_ask_the_host_for_more(tmp_path: Path, old: str, new: str) -> None:
    _case(tmp_path, "draft")
    expect_equal(unsafe(tmp_path / "draft"), [])
    (tmp_path / "draft/prompt.md").write_bytes(PROMPT.replace(old, new).encode())
    expect_equal(len(unsafe(tmp_path / "draft")), 1)


def test_a_grader_that_the_gate_refuses_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cases = tmp_path / "cases"
    _case(cases, "draft")
    (cases / "draft/graders/g.md").write_text(
        '---\ntype: "script"\n---\n', encoding="utf-8", newline="\n"
    )
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    expect_equal(run.main(argv, cases), CONFIG_ERROR)
    expect(
        "draft: g.md: the digest covers only the types" in capsys.readouterr().err,
        "the error must name the grader and the rule",
    )


def test_a_linked_case_stops_the_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _case(tmp_path, "real")
    (tmp_path / "cases").mkdir()
    symlink_or_skip(tmp_path / "cases/linked", tmp_path / "real")
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    expect_equal(run.main(argv, tmp_path / "cases"), CONFIG_ERROR)
    expect("linked: holds a symlink" in capsys.readouterr().err, "the error must name the link")


@pytest.mark.parametrize("only", [[], ["--only", "asks-first"]])
def test_the_host_gets_no_file_outside_the_checked_cases(tmp_path: Path, only: list[str]) -> None:
    # The host runs each case.yaml and prompt.md below its root.
    cases = tmp_path / "cases"
    _case(cases, "asks-first")
    (cases / "case.yaml").write_text("x", encoding="utf-8")
    (cases / "prompt.md").write_text(PROMPT.replace("Read", "Bash"), encoding="utf-8")
    if only:
        (cases / "other/mocks").mkdir(parents=True)
        (cases / "other/case.yaml").write_text("x", encoding="utf-8")
    out = tmp_path / "work"
    expect_equal(run.main(["--out", str(out), *OPTIONS, *only, "--dry-run"], cases), 0)
    evals = out / "root/evals"
    staged = sorted(p.relative_to(evals).as_posix() for p in evals.rglob("*") if p.is_file())
    expect_equal(staged, ["asks-first/graders/g.md", "asks-first/prompt.md"])


@pytest.mark.parametrize("name", ["none", "../skills", "asks-first/graders"])
def test_only_names_a_case_of_this_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    cases = tmp_path / "cases"
    _case(cases, "asks-first")
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run", "--only", name]
    expect_equal(run.main(argv, cases), CONFIG_ERROR)
    expect("--only names no case" in capsys.readouterr().err, "the error must name the option")


def test_the_documented_command_needs_no_yaml_library(tmp_path: Path) -> None:
    # The README says `python3`, and that interpreter can lack PyYAML.
    path = str(REPO / "evals/corrections/run.py")
    start = "import runpy, sys; sys.modules['yaml'] = None; sys.argv = sys.argv[1:]; "
    argv = [path, "--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    code, _, stderr = run_subprocess(
        [sys.executable, "-c", f"{start}runpy.run_path(sys.argv[0], run_name='__main__')", *argv],
        timeout=60,
        cwd=REPO,
    )
    expect_equal((code, stderr), (0, ""))


def test_no_optimizer_names_the_correction_tree() -> None:
    # The held-out property is a path boundary: code that improves a skill must not read here.
    code, stdout, _ = run_subprocess(
        ["git", "grep", "-lF", "evals/corrections", "--", "scripts/eval", "src/claude/skills"],
        timeout=60,
        cwd=REPO,
    )
    expect_equal((code, stdout), (1, ""))
