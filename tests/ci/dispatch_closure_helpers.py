"""Shared fixtures for the dispatch closure tests (scripts/ci/verify_dispatch_closure.py)."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from scripts.ci import verify_dispatch_closure as vdc  # noqa: E402

GATE = vdc.GATE
CONFIG = vdc.CONFIG
VERIFIER = ".claude/skills/demo/scripts/verify.py"
HELPER = ".claude/skills/demo/scripts/helper.py"
DEMO_LINK = ".claude/skills/demo"
DEMO_TARGET = "src/claude/skills/demo"
BINPLACE = "templates/platforms/binplace.yaml"
# `lib` and `hooks-github` are link rows whose class is not exempt.
ROWS: list[dict[str, object]] = [
    {"class": name, "plugin_tree": plugin, "install_tree": install, "link": True}
    for name, plugin, install in (
        ("skills", "src/claude/skills", ".claude/skills"),
        ("skills-codex", "src/codex/skills", ".agents/skills"),
        ("rules", "src/claude/rules", ".claude/rules"),
        ("instructions-github", "src/copilot-cli/instructions", ".github/instructions"),
        ("agents", "src/claude/agents", ".claude/agents"),
        ("agents-github", "src/copilot-cli/agents", ".github/agents"),
        ("lib", "src/claude/lib", ".claude/lib"),
        ("hooks-github", "src/copilot-cli/hooks", ".github/hooks"),
    )
]
RULE_LINKS = {
    ".claude/rules/core.md": "src/claude/rules/core.md",
    ".github/instructions/core.instructions.md": (
        "src/copilot-cli/instructions/core.instructions.md"
    ),
}
AGENT_LINKS = {
    ".claude/agents/judge.md": "src/claude/agents/judge.md",
    ".github/agents/judge.agent.md": "src/copilot-cli/agents/judge.agent.md",
}


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    )


def link_demo_skill(root: Path) -> None:
    """Move the demo skill under src/claude/skills and link .claude/skills/demo to it (ADR-119)."""
    (root / "src/claude/skills").mkdir(parents=True, exist_ok=True)
    git(root, "mv", DEMO_LINK, DEMO_TARGET)
    (root / DEMO_LINK).symlink_to("../../src/claude/skills/demo")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "link the demo skill")


def write(root: Path, relative: str, body: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


def new_file_links(head: Path, links: dict[str, str]) -> None:
    for install, plugin in links.items():
        write(head, plugin, "# New\n")
        link = head / install
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(f"../../{plugin}")
        except OSError as exc:
            pytest.skip(f"symlink creation unsupported: {exc}")


def run(trees: tuple[Path, Path]) -> vdc.Report:
    base, head = trees
    return vdc.verify(base, head, "HEAD")


def rev(root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()


def upstream_with_pr(base: Path, edit: dict[str, str], attributes: str = "") -> tuple[Path, str]:
    """A repository holding the base history plus one commit at refs/pull/1/head."""
    upstream = base.parent / "upstream"
    subprocess.run(
        ["git", "clone", "-q", str(base), str(upstream)], capture_output=True, check=True
    )
    git(upstream, "config", "user.email", "t@example.invalid")
    git(upstream, "config", "user.name", "t")
    for relative, body in edit.items():
        write(upstream, relative, body)
    if attributes:
        (upstream / ".gitattributes").write_text(attributes, encoding="utf-8")
    git(upstream, "add", "-A")
    git(upstream, "commit", "-q", "-m", "pull request")
    sha = rev(upstream)
    git(upstream, "update-ref", "refs/pull/1/head", sha)
    return upstream, sha
