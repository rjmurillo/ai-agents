"""`evals/corrections/run.py`: it stages only the correction cases, without the answers.

The dry run builds the real scratch root from this repository and starts no model.
"""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from typing import Any

import pytest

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
    for file in ("graders/g.md", "controls.json", "provenance.json"):
        (cases / name / file).write_text("{}", encoding="utf-8")
    (cases / name / "prompt.md").write_text(prompt, encoding="utf-8")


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
    # No --dry-run: a refusal that came too late would start the host.
    cases = tmp_path / "cases"
    _case(cases, "asks-first")
    _case(cases, "draft", PROMPT.replace("Read", "Bash"))
    out = tmp_path / "work"
    assert _run().main(["--out", str(out), *OPTIONS, *only], cases) == 2
    assert "draft: allowed_tools must list only" in capsys.readouterr().err
    assert not out.exists()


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
