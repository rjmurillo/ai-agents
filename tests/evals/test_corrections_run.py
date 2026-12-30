"""`evals/corrections/run.py`: it stages only the correction cases, without the answers.

The dry run builds the real scratch root from this repository and starts no model.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.validation.check_correction_cases import unsafe
from tests.ci.publish_wiki_helpers import symlink_or_skip

REPO = Path(__file__).resolve().parents[2]


PROMPT = '---\ntags: []\nallowed_tools: ["Read"]\nartifact_publish: false\n---\nTask.\n'
OPTIONS = ["--max-cost-usd", "1", "--judge-model", "j", "--stage", "0", "--kind", "baseline"]


def _run() -> Any:
    path = REPO / "evals/corrections/run.py"
    spec = importlib.util.spec_from_file_location("corrections_run", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
    module = _run()
    _case(tmp_path / "cases", "asks-first")
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    assert module.main(argv, tmp_path / "cases") == 0
    evals = tmp_path / "work/root/evals"
    staged = sorted(p.relative_to(evals).as_posix() for p in evals.rglob("*") if p.is_file())
    assert staged == ["asks-first/graders/g.md", "asks-first/prompt.md"]
    assert "claude plugin eval" in capsys.readouterr().out
    assert module.main([*argv[2:], "--out", str(REPO / "evals/x")], tmp_path / "cases") == 2


@pytest.mark.parametrize("only", [[], ["--only", "draft"]])
def test_an_unsafe_draft_stops_before_the_host_starts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], only: list[str]
) -> None:
    cases = tmp_path / "cases"
    _case(cases, "asks-first")
    _case(cases, "draft", PROMPT.replace("Read", "Bash"))
    out = tmp_path / "work"
    assert _run().main(["--out", str(out), *OPTIONS, *only, "--dry-run"], cases) == 2
    assert "draft: allowed_tools must list only" in capsys.readouterr().err
    assert not out.exists()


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
    assert unsafe(tmp_path / "draft") == []
    (tmp_path / "draft/prompt.md").write_bytes(PROMPT.replace(old, new).encode())
    assert len(unsafe(tmp_path / "draft")) == 1


def test_a_grader_that_the_gate_refuses_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cases = tmp_path / "cases"
    _case(cases, "draft")
    (cases / "draft/graders/g.md").write_text(
        '---\ntype: "script"\n---\n', encoding="utf-8", newline="\n"
    )
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    assert _run().main(argv, cases) == 2
    assert "draft: g.md: the digest covers only the types" in capsys.readouterr().err


def test_a_linked_case_stops_the_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _case(tmp_path, "real")
    (tmp_path / "cases").mkdir()
    symlink_or_skip(tmp_path / "cases/linked", tmp_path / "real")
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    assert _run().main(argv, tmp_path / "cases") == 2
    assert "linked: holds a symlink" in capsys.readouterr().err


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
    assert _run().main(["--out", str(out), *OPTIONS, *only, "--dry-run"], cases) == 0
    evals = out / "root/evals"
    staged = sorted(p.relative_to(evals).as_posix() for p in evals.rglob("*") if p.is_file())
    assert staged == ["asks-first/graders/g.md", "asks-first/prompt.md"]


@pytest.mark.parametrize("name", ["none", "../skills", "asks-first/graders"])
def test_only_names_a_case_of_this_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    cases = tmp_path / "cases"
    _case(cases, "asks-first")
    argv = ["--out", str(tmp_path / "work"), *OPTIONS, "--dry-run", "--only", name]
    assert _run().main(argv, cases) == 2
    assert "--only names no case" in capsys.readouterr().err


def test_the_documented_command_needs_no_yaml_library(tmp_path: Path) -> None:
    # The README says `python3`, and that interpreter can lack PyYAML.
    path = str(REPO / "evals/corrections/run.py")
    start = "import runpy, sys; sys.modules['yaml'] = None; sys.argv = sys.argv[1:]; "
    argv = [path, "--out", str(tmp_path / "work"), *OPTIONS, "--dry-run"]
    done = subprocess.run(
        [sys.executable, "-c", f"{start}runpy.run_path(sys.argv[0], run_name='__main__')", *argv],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert (done.returncode, done.stderr) == (0, "")


def test_no_optimizer_names_the_correction_tree() -> None:
    # The held-out property is a path boundary: code that improves a skill must not read here.
    listed = subprocess.run(
        ["git", "grep", "-lF", "evals/corrections", "--", "scripts/eval", "src/claude/skills"],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert (listed.returncode, listed.stdout) == (1, "")
