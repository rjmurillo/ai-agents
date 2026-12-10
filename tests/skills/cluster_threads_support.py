#!/usr/bin/env python3
"""Shared loaders and thread fixtures for cluster_threads tests."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

SCRIPT = str(
    Path(__file__).resolve().parents[2]
    / ".claude"
    / "skills"
    / "pr"
    / "scripts"
    / "cluster_threads.py"
)


def load_cluster_module():
    spec = importlib.util.spec_from_file_location("cluster_threads", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def repo_root() -> Path:
    for candidate in Path(SCRIPT).resolve().parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    raise AssertionError("repo root not found")


def write_repo_threads_file(name: str, payload: object) -> tuple[str, Path]:
    absolute_path = repo_root() / f".cluster-threads-{name}.json"
    absolute_path.write_text(json.dumps(payload), encoding="utf-8")
    return absolute_path.name, absolute_path


def thread(thread_id: str, path: str, body: str) -> dict[str, str]:
    """Build a canonical flat thread dict (transform_review_thread shape)."""
    return {"thread_id": thread_id, "path": path, "first_comment_body": body}
