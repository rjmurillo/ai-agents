"""Verify the dispatch asset contract introduced by PR #8114."""

from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path

import pytest
import yaml

from tests.require_support import require

ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = Path("skills/pr/pr-review-config.yaml")
CLUSTER_PATH = Path("skills/pr/scripts/cluster_threads.py")


@pytest.mark.parametrize("plugin", ["claude", "copilot-cli"])
def test_dispatch_config_names_an_executable_clustering_script(
    plugin: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plugin_root = ROOT / "src" / plugin
    config_path = plugin_root / CONFIG_PATH
    script_path = plugin_root / CLUSTER_PATH
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    for platform in ("claude_code", "copilot"):
        command = config["scripts"][platform]["cluster_threads"]
        require(CLUSTER_PATH.as_posix() in command, f"{plugin} {platform}: {command}")
    require(bool(config["completion_criteria"]), f"{plugin}: missing completion criteria")

    # Run the shipped CLI entry point against an offline saved response.
    (tmp_path / "pyproject.toml").write_text("[project]\nname='dispatch-test'\n", encoding="utf-8")
    (tmp_path / "threads.json").write_text("[]", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(
        sys, "argv", [str(script_path), "--pull-request", "1", "--threads-file", "threads.json"]
    )
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(script_path), run_name="__main__")
    output = capsys.readouterr()
    require(result.value.code == 0, output.err)
    report = json.loads(output.out)
    expected = {
        "pull_request": 1,
        "thread_count": 0,
        "cluster_count": 0,
        "warning": False,
        "clusters": [],
    }
    require(report == expected, f"{plugin}: expected {expected!r}, got {report!r}")
