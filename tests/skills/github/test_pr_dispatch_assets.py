"""Verify the dispatch asset contract introduced by PR #8114."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = Path("skills/pr/pr-review-config.yaml")
CLUSTER_PATH = Path("skills/pr/scripts/cluster_threads.py")


@pytest.mark.parametrize("plugin", ["claude", "copilot-cli"])
def test_dispatch_config_names_an_executable_clustering_script(plugin: str, tmp_path: Path) -> None:
    plugin_root = ROOT / "src" / plugin
    config_path = plugin_root / CONFIG_PATH
    script_path = plugin_root / CLUSTER_PATH
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    for platform in ("claude_code", "copilot"):
        assert CLUSTER_PATH.as_posix() in config["scripts"][platform]["cluster_threads"]
    assert config["completion_criteria"]

    # The named script should produce a clustering report for a saved response.
    # A temporary repository root makes the test independent of live GitHub.
    (tmp_path / "pyproject.toml").write_text("[project]\nname='dispatch-test'\n", encoding="utf-8")
    (tmp_path / "threads.json").write_text("[]", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script_path), "--pull-request", "1", "--threads-file", "threads.json"],
        cwd=tmp_path,
        env={**os.environ, "GITHUB_WORKSPACE": str(tmp_path)},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "pull_request": 1,
        "thread_count": 0,
        "cluster_count": 0,
        "warning": False,
        "clusters": [],
    }
