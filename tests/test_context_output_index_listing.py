"""A staged context output check lists the Git index once, not once per directory."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(
    0,
    str(Path(__file__).parent.parent / ".claude" / "skills" / "context-optimizer" / "scripts"),
)

import context_output_storage as storage
from extract_and_index import check_manifest, extract_and_index
from test_extract_and_index import SAMPLE_DOC

from tests.build_scripts.orphan_test_helpers import git
from tests.lib.expectations import expect_equal, expect_in

# "a-b" sorts between "a" and "a/...", so a wrong range takes files of its neighbor.
NAMES = ["a", "a-b", "b"]


@pytest.fixture
def manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Three staged sources, each with its own output directory.
    monkeypatch.setattr("extract_and_index.count_tokens", lambda text: len(text.split()))
    entries = []
    for name in NAMES:
        entry = {"source": f"{name}.md", "index": f"out/{name}/index.md"}
        entry["detail_dir"] = entry["detail_ref"] = f"out/{name}/details"
        details = tmp_path / entry["detail_dir"]
        details.mkdir(parents=True)
        (tmp_path / entry["source"]).write_text(SAMPLE_DOC, encoding="utf-8")
        result = extract_and_index(SAMPLE_DOC, details, entry["detail_ref"], repo_root=tmp_path)
        (tmp_path / entry["index"]).write_text(result.index_content, encoding="utf-8")
        entries.append(entry)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"output_root": "out", "entries": entries}), encoding="utf-8")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    return path


def _watch_listings(monkeypatch: pytest.MonkeyPatch, option: str = "--cached") -> list[list[str]]:
    """Record each listing of the index, and list with ``option``.

    Returns:
        The list that receives the commands.
    """
    listings: list[list[str]] = []
    run = storage.subprocess.run

    def record(command, **options):
        if "ls-files" not in command:
            return run(command, **options)
        listings.append(command)
        return run([option if word == "--cached" else word for word in command], **options)

    monkeypatch.setattr(storage.subprocess, "run", record)
    return listings


def test_one_listing_serves_every_directory(
    manifest: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listings = _watch_listings(monkeypatch)

    staged = check_manifest(manifest, manifest.parent, staged=True)

    expect_equal(staged, check_manifest(manifest, manifest.parent, staged=False))
    expect_equal(staged.issues, [])
    expect_equal(len(listings), 1)


def test_the_next_check_sees_a_changed_index(manifest: Path) -> None:
    expect_equal(check_manifest(manifest, manifest.parent, staged=True).issues, [])
    detail = min((manifest.parent / "out/a-b/details").iterdir())
    git(manifest.parent, "rm", "-q", "--cached", detail.relative_to(manifest.parent).as_posix())

    issues = check_manifest(manifest, manifest.parent, staged=True).issues

    expect_equal(len(issues), 1)
    expect_in(detail.name, issues[0])


def test_a_failed_listing_is_an_error_and_not_an_empty_directory(
    manifest: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _watch_listings(monkeypatch, "--no-such-option")

    with pytest.raises(RuntimeError, match="Unable to list the Git index"):
        check_manifest(manifest, manifest.parent, staged=True)
