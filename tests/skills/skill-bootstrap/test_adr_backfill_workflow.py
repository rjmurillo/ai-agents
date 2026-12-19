"""Run the documented ADR backfill commands from each shipped skill directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from adr_helpers import commit, git, new_repo, run_cli, write

ROOT = Path(__file__).resolve().parents[3]
ADR_DIR = ".project-toolkit/architecture"
OUTPUT_ROOT = ".claude/skills"


@pytest.fixture(params=["claude", "codex", "copilot-cli", "cursor", "hermes", "muse"])
def scripts(request: pytest.FixtureRequest) -> Path:
    pack = "hermes/project-toolkit-authoring" if request.param == "hermes" else request.param
    return ROOT / "src" / pack / "skills" / "skill-bootstrap" / "scripts"


def _run(scripts: Path, repo: Path, cli: str, *args: str) -> dict[str, Any]:
    code, payload = run_cli(*args, cwd=repo, script=scripts / cli)
    assert code == 0, payload
    return payload


def test_scan_then_draft_only_the_approved_decision(scripts: Path, tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "consumer repo")
    git(repo, "remote", "add", "origin", "https://github.com/example/consumer.git")
    old = write(
        repo, f"{ADR_DIR}/ADR-122-storage.md", "# ADR-122: Storage\n\n## Status\n\nAccepted\n"
    )
    original = old.read_bytes()
    commit(repo, "docs: record the storage ADR")
    approved = commit(
        repo,
        "feat(storage)!: Store events in SQLite\n\n"
        "We chose SQLite because replay must run offline.",
    )
    declined = commit(repo, "feat(api)!: Replace the v1 endpoint")
    snapshot = str(tmp_path / "snapshot.json")
    report = str(tmp_path / "scan.json")
    scope = ("--repo", ".", "--output-root", OUTPUT_ROOT)
    _run(scripts, repo, "bootstrap_boundary.py", "snapshot", *scope, "--out", snapshot)

    located = _run(scripts, repo, "bootstrap_adr.py", "locate", "--repo", ".")
    assert (located["primary"], located["next_number"]) == (ADR_DIR, 123)
    scan = _run(scripts, repo, "bootstrap_adr.py", "scan", "--repo", ".", "--out", report)
    assert {candidate["id"] for candidate in scan["candidates"]} == {
        f"c-{approved[:7]}",
        f"c-{declined[:7]}",
    }
    verify = ("verify", *scope, "--snapshot", snapshot)
    assert _run(scripts, repo, "bootstrap_boundary.py", *verify)["changed"] == []

    _run(
        scripts,
        repo,
        "bootstrap_adr.py",
        "draft",
        "--scan",
        report,
        "--id",
        f"c-{approved[:7]}",
        "--out",
        ADR_DIR,
        "--status",
        "Proposed",
    )
    draft = old.with_name("ADR-123-store-events-in-sqlite.md")
    text = draft.read_text(encoding="utf-8")
    assert text.startswith("# ADR-123: Store events in SQLite\n")
    assert "## Status\n\nProposed\n" in text
    assert "> We chose SQLite because replay must run offline." in text
    assert f"https://github.com/example/consumer/commit/{approved}" in text
    assert old.read_bytes() == original
    verified = _run(
        scripts,
        repo,
        "bootstrap_boundary.py",
        *verify,
        "--also-create",
        draft.relative_to(repo).as_posix(),
    )
    assert verified["changed"] == [draft.relative_to(repo).as_posix()]
    assert verified["violations"] == []

    rescan = _run(
        scripts,
        repo,
        "bootstrap_adr.py",
        "scan",
        "--repo",
        ".",
        "--out",
        str(tmp_path / "rescan.json"),
    )
    assert [candidate["id"] for candidate in rescan["candidates"]] == [f"c-{declined[:7]}"]
