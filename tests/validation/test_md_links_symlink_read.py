"""The link check reads all tracked symlinks in one git process.

- positive: each target is read, for the index and for a commit.
- negative: a blob that git cannot read is an error, not an empty target.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

import scripts.validation.check_md_links as check_md_links
from tests.lib.expectations import expect_equal
from tests.validation.test_check_md_links import _git, make_repo


def _track_links(repo: Path, count: int) -> dict[str, str]:
    """Track ``count`` symlinks and return their targets by path."""
    links = {f"links/l{number}": f"../docs/target-{number}.md" for number in range(count)}
    (repo / "links").mkdir()
    for name, target in links.items():
        try:
            (repo / name).symlink_to(target)
        except OSError:
            pytest.skip("symlinks unavailable")
    _git(repo, "add", "-A")
    return links


@pytest.mark.parametrize("ref", [None, "HEAD"])
def test_inventory_reads_every_symlink_in_one_git_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ref: str | None
) -> None:
    repo = make_repo(tmp_path, {"docs/a.md": "fine\n"}, commit=True)
    links = _track_links(repo, 5)
    _git(repo, "commit", "-q", "-m", "test: track links")
    calls: list[str] = []
    real_run = subprocess.run

    def recorded(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command[1])
        return real_run(command, **options)

    monkeypatch.setattr(subprocess, "run", recorded)

    inventory = check_md_links.tracked_inventory(repo, ref)

    expect_equal(inventory.symlinks, links)
    expect_equal(calls, ["ls-tree" if ref else "ls-files", "cat-file"])


def test_missing_symlink_blob_is_an_error_not_an_empty_target(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, {"docs/a.md": "fine\n"})
    _git(repo, "update-index", "--add", "--cacheinfo", f"120000,{'1' * 40},links/gone")

    with pytest.raises(ValueError, match="cannot read the tracked symlinks"):
        check_md_links.tracked_inventory(repo)
