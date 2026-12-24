"""Governance docs must not require an agent to run a raw ``gh`` command.

``AGENTS.md`` lists raw ``gh`` under Never. Step 0 of
``SECURITY-REVIEW-PROTOCOL.md`` is a MUST step and showed a raw ``gh api``
block, so following the protocol broke the rule (issue #7894).

The scan covers the two places that hand an agent a command: a fenced block,
and a line that says MUST and names the command in a code span. Other prose is
not scanned, so a pass does not prove that no sentence suggests raw ``gh``.
``scripts/detect_skill_violation.py`` differs: it matches a fixed list of ``gh``
subcommands anywhere in a file, reports one per file, and exits 0 on a finding.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

REPO_ROOT = Path(__file__).resolve().parents[1]
GOVERNANCE_DIR = REPO_ROOT / ".agents" / "governance"
PROTOCOL = GOVERNANCE_DIR / "SECURITY-REVIEW-PROTOCOL.md"
PRESTEP = "src/claude/skills/review/scripts/codeql_prestep.py"

_QUOTE = re.compile(r"^\s*(?:>\s?)+")
_FENCE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?(`{3,}(?=[^`]*$)|~{3,})(.*)$")
# ``gh auth token`` is exempt: it reads the local credential, calls no
# repository API, and has no skill script.
_GH = r"gh\s+(?!auth\s+token\b)[a-z-]"
# Command position: line start, or after a shell operator, a substitution, or a
# prompt, with common keywords, wrappers, and assignments in between.
_RAW_GH = re.compile(
    r"(?:^|[|;&(`]|\$ |> )\s*"
    r"(?:(?:if|while|until|then|do|else|!|time|sudo|env|xargs|exec|timeout\s+\S+)\s+"
    r"|[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|[^\s\"'])*\s+)*" + _GH
)
_REQUIRED_GH = re.compile(r"\bMUST\b(?! NOT)(?=.*`" + _GH + r")|`" + _GH + r".*\bMUST\b(?! NOT)")


def raw_gh_lines(markdown: str) -> list[int]:
    """Find the lines that tell an agent to run raw ``gh``.

    Returns:
        The 1-based line numbers, in order.
    """
    hits: list[int] = []
    opener = ""
    for number, raw_line in enumerate(markdown.splitlines(), 1):
        line = _QUOTE.sub("", raw_line)
        fence = _FENCE.match(line)
        if fence and not opener:
            opener = fence.group(1)
        elif fence and fence.group(1).startswith(opener) and not fence.group(2).strip():
            opener = ""
        elif opener:
            if not line.lstrip().startswith("#") and _RAW_GH.search(line):
                hits.append(number)
        elif _REQUIRED_GH.search(line):
            hits.append(number)
    return hits


@pytest.mark.parametrize(
    "command",
    [
        "gh api repos/o/r/code-scanning/alerts \\",
        "  gh pr view 1 --json body",
        "$ gh run list",
        "PS> gh pr list",
        "GH_TOKEN=x gh issue list",
        'BODY="a b" gh pr create',
        'PATH="$HOME/bin":$PATH gh pr view 1',
        "body=$(gh pr view 1)",
        "true && gh pr merge 1",
        "if gh pr view 1; then",
        "for n in 1 2; do gh pr view $n; done",
        "! gh pr view 1",
        "xargs gh pr view",
        "timeout 30 gh api x",
        "gh -R o/r pr view 1",
        "gh auth login",
    ],
)
def test_scan_finds_a_fenced_raw_command(command: str) -> None:
    verify_equal(raw_gh_lines(f"text\n\n```bash\n{command}\n```\n"), [4])


@pytest.mark.parametrize(
    "line",
    [
        "| MUST run `gh act` locally | AGENTS.md | transcript |",
        "- [ ] Run `gh act` locally before pushing (MUST)",
    ],
)
def test_scan_finds_a_required_raw_command_in_prose(line: str) -> None:
    verify_equal(raw_gh_lines(line), [1])


@pytest.mark.parametrize(
    "markdown",
    [
        "",
        "Prose may name `gh api` or say gh pr view.\n",
        "MUST NOT run `gh pr create`.\n",
        "MUST NOT use raw `gh` commands when a skill exists.\n",
        "```bash\npython3 .claude/skills/github/scripts/pr/get_pr_context.py\n```\n",
        "```bash\n# (gh api) runs inside the script\n```\n",
        "```text\nhigh pr count\n```\n",
        '```bash\nCOPILOT_GITHUB_TOKEN="$(gh auth token)" git push\n```\n',
        "```bash\ntrue\n```\ngh pr view 1\n",
        "``` x ``` is a code span\ngh pr view 1\n",
    ],
)
def test_scan_ignores_text_that_requires_no_raw_command(markdown: str) -> None:
    verify_equal(raw_gh_lines(markdown), [])


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("````md\n```bash\n```\ngh pr view 1\n````\n", [4]),
        ("~~~bash\ntrue\ngh pr view 1\n", [3]),
        ("> ```bash\n> gh pr view 1\n> ```\n", [2]),
        ("- ```bash\n  gh pr view 1\n  ```\n", [2]),
    ],
    ids=["shorter-inner-fence", "unclosed", "blockquote", "list-item"],
)
def test_scan_tracks_fence_shapes(markdown: str, expected: list[int]) -> None:
    verify_equal(raw_gh_lines(markdown), expected)


def test_scan_does_not_backtrack_on_a_line_of_quoted_assignments() -> None:
    # Overlapping value patterns take exponential time here and hit the suite timeout.
    line = 'A="x" ' * 200 + "true"

    verify_equal(raw_gh_lines(f"```bash\n{line}\n```\n"), [])


def test_no_governance_doc_requires_a_raw_gh_command() -> None:
    docs = sorted(GOVERNANCE_DIR.rglob("*.md"))
    verify(PROTOCOL in docs, "the scan must reach the protocol it guards")

    hits = [
        f"{doc.relative_to(REPO_ROOT)}:{number}"
        for doc in docs
        for number in raw_gh_lines(doc.read_text(encoding="utf-8"))
    ]

    verify(not hits, f"use a github skill script instead of raw gh: {hits}")


def test_protocol_step_0_allows_only_the_prestep() -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    step_0 = text.split("### Step 0:", 1)[1].split("\n### ", 1)[0]

    verify(PRESTEP in step_0, "Step 0 must name the pre-step")
    verify((REPO_ROOT / PRESTEP).is_file(), "the pre-step must exist")
    verify("`not attached` never means clean" in step_0, "no result must never read as clean")
    verify("code-scanning/alerts" not in step_0, "Step 0 must not show the alerts endpoint")
