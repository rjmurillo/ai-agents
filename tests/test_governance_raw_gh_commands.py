"""Governance docs must not hand an agent a raw ``gh`` command to run.

``AGENTS.md`` lists raw ``gh`` under Never. Step 0 of
``SECURITY-REVIEW-PROTOCOL.md`` is a MUST step and showed a raw ``gh api``
block, so following the protocol broke the rule (issue #7894). A fenced block
is the text an agent copies and runs, so this scan covers fenced lines only.
Prose may still name a ``gh`` command to describe a past failure.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
GOVERNANCE_DIR = REPO_ROOT / ".agents" / "governance"
PROTOCOL = GOVERNANCE_DIR / "SECURITY-REVIEW-PROTOCOL.md"
PRESTEP = "src/claude/skills/review/scripts/codeql_prestep.py"

_FENCE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$")
# ``gh`` in command position: line start, or after a shell operator, a
# substitution, an assignment prefix, or a prompt marker. ``gh auth`` is exempt:
# it reads the local credential, calls no repository API, and has no skill script.
_RAW_GH = re.compile(r"(?:^|[|;&(`]|\$ )\s*(?:[A-Za-z_]\w*=\S*\s+)*gh\s+(?!auth\b)[a-z]")


def raw_gh_lines(markdown: str) -> list[int]:
    """Return the 1-based numbers of fenced lines that run ``gh`` directly."""
    hits: list[int] = []
    opener = ""
    for number, line in enumerate(markdown.splitlines(), 1):
        fence = _FENCE.match(line)
        if fence and not opener:
            opener = fence.group(1)
            continue
        if fence and fence.group(1).startswith(opener) and not fence.group(2).strip():
            opener = ""
            continue
        if opener and _RAW_GH.search(line):
            hits.append(number)
    return hits


@pytest.mark.parametrize(
    "command",
    [
        "gh api repos/o/r/code-scanning/alerts \\",
        "  gh pr view 1 --json body",
        "$ gh run list",
        "GH_TOKEN=x gh issue list",
        "body=$(gh pr view 1)",
        "true && gh pr merge 1",
    ],
)
def test_scan_finds_a_fenced_raw_command(command: str) -> None:
    assert raw_gh_lines(f"text\n\n```bash\n{command}\n```\n") == [4]


@pytest.mark.parametrize(
    "markdown",
    [
        "",
        "Prose may name `gh api` or say gh pr view.\n",
        "```bash\npython3 .claude/skills/github/scripts/pr/get_pr_context.py\n```\n",
        "```bash\n# the script calls gh api for you\n```\n",
        "```text\nhigh pr count\n```\n",
        '```bash\nCOPILOT_GITHUB_TOKEN="$(gh auth token)" git push\n```\n',
        "```bash\ntrue\n```\ngh pr view 1\n",
    ],
)
def test_scan_ignores_text_that_runs_no_raw_command(markdown: str) -> None:
    assert raw_gh_lines(markdown) == []


def test_a_shorter_fence_does_not_close_a_longer_one() -> None:
    assert raw_gh_lines("````md\n```bash\n```\ngh pr view 1\n````\n") == [4]


def test_an_unclosed_fence_is_scanned_to_the_end() -> None:
    assert raw_gh_lines("~~~bash\ntrue\ngh pr view 1\n") == [3]


def test_no_governance_doc_shows_a_raw_gh_command() -> None:
    docs = sorted(GOVERNANCE_DIR.rglob("*.md"))
    assert PROTOCOL in docs, "the scan must reach the protocol it guards"

    hits = [
        f"{doc.relative_to(REPO_ROOT)}:{number}"
        for doc in docs
        for number in raw_gh_lines(doc.read_text(encoding="utf-8"))
    ]

    assert hits == [], "use a github skill script instead of raw gh"


def test_protocol_step_0_names_the_supported_reader() -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    step_0 = text.split("### Step 0:", 1)[1].split("\n### ", 1)[0]

    assert PRESTEP in step_0
    assert (REPO_ROOT / PRESTEP).is_file()
