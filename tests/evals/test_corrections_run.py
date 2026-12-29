"""`evals/corrections/run.py`: it stages only the correction cases, without the answers.

The dry run builds the real scratch root from this repository and starts no model.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def test_a_dry_run_stages_the_correction_cases_without_their_controls(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = REPO / "evals/corrections/run.py"
    spec = importlib.util.spec_from_file_location("corrections_run", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    case = tmp_path / "cases/asks-first"
    (case / "graders").mkdir(parents=True)
    for name in ("prompt.md", "graders/g.md", "controls.json", "provenance.json"):
        (case / name).write_text("{}", encoding="utf-8")
    argv = ["--out", str(tmp_path / "work"), "--max-cost-usd", "1", "--judge-model", "j"]
    argv += ["--stage", "0", "--kind", "baseline", "--dry-run"]
    assert module.main(argv, tmp_path / "cases") == 0
    evals = tmp_path / "work/root/evals"
    staged = sorted(p.relative_to(evals).as_posix() for p in evals.rglob("*") if p.is_file())
    assert staged == ["asks-first/graders/g.md", "asks-first/prompt.md"]
    assert "claude plugin eval" in capsys.readouterr().out
    assert module.main([*argv[2:], "--out", str(REPO / "evals/x")], tmp_path / "cases") == 2
