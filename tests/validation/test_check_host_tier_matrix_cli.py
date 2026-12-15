"""Config errors, wiring, and real-repository run of the host tier matrix gate."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.validation.host_tier_matrix_helpers import (
    GUIDE,
    REPO_ROOT,
    gate,
    make_repo,
    smoke_result,
    write,
)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_workflow_missing_is_a_config_error(repo: Path) -> None:
    (repo / gate.WORKFLOW).unlink()
    assert gate.main([str(repo)]) == 2


def test_workflow_without_jobs_mapping_is_a_config_error(repo: Path) -> None:
    write(repo, gate.WORKFLOW, "name: x\n")
    assert gate.main([str(repo)]) == 2


def test_workflow_that_is_a_list_is_a_config_error(repo: Path) -> None:
    write(repo, gate.WORKFLOW, "- a\n- b\n")
    assert gate.main([str(repo)]) == 2


def test_invalid_yaml_is_a_config_error(repo: Path) -> None:
    write(repo, gate.WORKFLOW, "jobs: [unclosed\n")
    assert gate.main([str(repo)]) == 2


def test_missing_doc_is_a_config_error(repo: Path) -> None:
    (repo / GUIDE).unlink()
    assert gate.main([str(repo)]) == 2


def test_missing_preset_is_a_config_error(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(smoke_result.PRESETS, gate.PRESET_NAME)
    assert gate.main([str(repo)]) == 2


def test_preset_import_failure_is_a_config_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a smoke_result module that cannot import exits 2 with a stderr message."""
    monkeypatch.setitem(sys.modules, "smoke_result", None)
    assert gate.main([str(repo)]) == 2
    assert "cannot import PRESETS" in capsys.readouterr().err


def test_preset_source_with_a_syntax_error_is_a_config_error(
    repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Negative: a broken smoke_result.py exits 2 with a stderr message, not a traceback."""
    broken = tmp_path_factory.mktemp("broken_preset")
    (broken / "smoke_result.py").write_text("def (:\n", encoding="utf-8")
    monkeypatch.delitem(sys.modules, "smoke_result")
    monkeypatch.syspath_prepend(str(broken))
    assert gate.main([str(repo)]) == 2
    assert "cannot import PRESETS" in capsys.readouterr().err


def test_invalid_root_is_a_config_error(tmp_path: Path) -> None:
    assert gate.main([str(tmp_path / "nope")]) == 2


def test_importable_as_a_package_module() -> None:
    from scripts.validation import check_host_tier_matrix as packaged

    assert packaged.find_violations is not None


def test_repository_matrix_matches_the_workflow(capsys: pytest.CaptureFixture[str]) -> None:
    """Positive: the real README, install guide, and workflow agree. CI enforces the gate here."""
    code = gate.main([str(REPO_ROOT)])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert "[PASS] host tier matrix:" in captured.out
