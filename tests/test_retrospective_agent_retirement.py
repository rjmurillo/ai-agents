"""The retrospective agent is retired and the retrospective skill stays.

The agent left the toolkit on 2026-12-01 (Refs D4). These cases check that no agent
file ships, that live files do not read the removed agent paths, that the Copilot
post-PR prompt points at the skill, and that both IDE and Muse upgrade steps retire
the agent file.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL = REPO_ROOT / "src" / "claude" / "skills" / "retrospective" / "SKILL.md"
GUIDE = REPO_ROOT / "docs" / "training" / "install-on-every-host.md"
PROMPT = REPO_ROOT / ".github" / "prompts" / "post-pr-retrospective.md"

REMOVED_PATH = re.compile(
    r"agents/retrospective\.|retrospective\.agent\.md|retrospective\.shared\.md"
    r"|retrospective\.(?:claude|copilot)\.md\.tmpl|partials/retrospective-"
)
LIVE_ROOTS = ("build", "scripts", "tests", "templates", "src", ".github", "docs", ".claude")
LIVE_FILES = ("README.md", "llms.txt")
LIVE_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".tmpl", ".mustache", ".txt", ".toml"}
# The retired-agent register names the removed paths on purpose.
HISTORY = {
    REPO_ROOT / "docs" / "agents" / "README.md",
    REPO_ROOT / "tests" / "test_retrospective_agent_retirement.py",
}
RETIRE_LOOP = re.compile(r"^\s*for name in (?P<names>[a-z -]+); do$", re.MULTILINE)


def _live_files() -> list[Path]:
    found = [REPO_ROOT / name for name in LIVE_FILES]
    for root in LIVE_ROOTS:
        base = REPO_ROOT / root
        found.extend(
            path
            for path in base.rglob("*")
            if path.suffix in LIVE_SUFFIXES and path.is_file() and ".git" not in path.parts
        )
    return [path for path in found if path not in HISTORY]


def test_no_retrospective_agent_file_ships() -> None:
    shipped = [
        path.relative_to(REPO_ROOT).as_posix()
        for pattern in (
            "src/*/agents/retrospective*",
            "src/vs-code-agents/retrospective*",
            ".claude/agents/retrospective*",
            ".github/agents/retrospective*",
            "templates/agents/retrospective*",
            "templates/agents/partials/retrospective-*",
        )
        for path in REPO_ROOT.glob(pattern)
    ]
    assert shipped == []


def test_retrospective_skill_still_ships() -> None:
    assert SKILL.is_file()


def test_live_files_do_not_read_the_removed_agent_paths() -> None:
    hits = []
    for path in _live_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if REMOVED_PATH.search(text):
            hits.append(path.relative_to(REPO_ROOT).as_posix())
    assert hits == []


def test_post_pr_prompt_names_a_skill_path_that_exists() -> None:
    text = PROMPT.read_text(encoding="utf-8")
    named = re.findall(r"`(\.claude/skills/retrospective/[^`]+)`", text)
    assert named
    assert all((REPO_ROOT / rel).is_file() for rel in named)
    assert "retrospective agent" not in text.lower()


def test_both_upgrade_retire_loops_include_retrospective() -> None:
    loops = [
        match.group("names").split()
        for match in RETIRE_LOOP.finditer(GUIDE.read_text(encoding="utf-8"))
        if "janitor" in match.group("names")
    ]
    assert loops
    assert all("retrospective" in names for names in loops)
