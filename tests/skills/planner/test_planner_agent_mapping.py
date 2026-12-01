"""Planner delegations map to real agents and fall back when one is missing.

Planner once named `developer`, `debugger` and `quality-reviewer`, which no
template defines. They map to `implementer`, `analyst`, `critic` (plan review),
and `code-reviewer` (reconciliation and post-implementation review). Codex and
Muse Code do not install the read-only agents `analyst`, `comment-analyzer`,
and `code-reviewer`, so every planner SKILL.md carries the host-delegation
paragraph that runs a missing agent's step in the current session.
`test_planner_delegation_targets.py` checks that every named agent exists.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.skills.planner_guidance import executor, flatten, planner

REPO_ROOT = Path(__file__).resolve().parents[3]
AGENT_TEMPLATES = REPO_ROOT / "templates" / "agents"
PLANNER_TEMPLATE = REPO_ROOT / "templates" / "skills" / "planner.SKILL.md.tmpl"
PLANNER_DOCS_PAGE = REPO_ROOT / "docs" / "skills" / "planner.md"
# Every on-disk planner tree, found by glob so a new mirror cannot go unchecked.
PLANNER_ROOTS = tuple(
    sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for path in (
            *REPO_ROOT.glob("src/*/skills/planner"),
            *REPO_ROOT.glob("src/*/*/skills/planner"),
            REPO_ROOT / ".claude" / "skills" / "planner",
        )
        if path.is_dir()
    )
)
DELEGATION_MARKER = "**Delegation on each host.**"
NOT_INSTALLED_FALLBACK = "no `X` agent is installed, run the step yourself in this session"
AGENT_REF_RE = re.compile(r"@agent-([a-z][a-z0-9]*(?:-[a-z0-9]+)*)")
CRITIC_VERDICT_ROW_RE = re.compile(r"^\| \*\*([A-Z_]+)\*\* \|", re.MULTILINE)


def _planner_outputs() -> dict[str, str]:
    return {f"review step {s}": flatten(planner.get_review_step_guidance(s, 2)) for s in (1, 2)}


def _executor_outputs() -> dict[str, str]:
    plan = "plans/example.md"
    return {
        f"execution step {s}": flatten(executor.get_step_guidance(s, plan, "go"))
        for s in range(1, 8)
    }


def squash(text: str) -> str:
    """Collapse line breaks and runs of spaces so a phrase can span emitted lines."""
    return " ".join(text.split())


def agent_targets(text: str) -> set[str]:
    return set(AGENT_REF_RE.findall(text))


def test_review_step_2_delegates_plan_review_to_critic() -> None:
    text = _planner_outputs()["review step 2"]
    assert agent_targets(text) == {"critic"}
    assert "APPROVED | APPROVED_WITH_CONCERNS | NEEDS_REVISION" in text
    assert "<mode>" not in text


def critic_verdicts() -> set[str]:
    """Every verdict token in the critic agent's verdict table."""
    critic = (AGENT_TEMPLATES / "critic.shared.md").read_text(encoding="utf-8")
    return set(CRITIC_VERDICT_ROW_RE.findall(critic))


def test_planner_roots_are_found_on_disk() -> None:
    assert "src/claude/skills/planner" in PLANNER_ROOTS
    assert len(PLANNER_ROOTS) >= 6


def test_critic_verdict_table_is_found() -> None:
    assert {"APPROVED", "NEEDS_REVISION"} <= critic_verdicts()


def test_review_step_2_routes_every_critic_verdict() -> None:
    text = squash(_planner_outputs()["review step 2"])
    routing = text.split("After the critic returns its verdict:", 1)[1]
    missing = {v for v in critic_verdicts() if not re.search(rf"\b{v}\b", routing)}
    assert not missing, f"review step 2 has no next step for: {sorted(missing)}"


@pytest.mark.parametrize("path", [PLANNER_TEMPLATE, PLANNER_DOCS_PAGE], ids=["skill", "docs"])
def test_page_gives_a_next_step_for_every_critic_verdict(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    missing = {v for v in critic_verdicts() if not re.search(rf"\b{v}\b", text)}
    assert not missing, f"{path.name} omits critic verdicts: {sorted(missing)}"
    assert "PASS_WITH_CONCERNS" not in text
    assert "NEEDS_CHANGES" not in text


def test_reconciliation_skips_a_milestone_only_on_proof() -> None:
    text = squash(_executor_outputs()["execution step 2"])
    assert "Files: [the milestone's file paths" in text
    assert "A criterion you could not check is [FAIL], not [PASS]" in text
    assert "Every criterion [PASS] with evidence: SATISFIED" in text
    assert "A criterion missing from the report counts as [FAIL]" in text
    assert "a milestone with no acceptance criteria is NOT_SATISFIED" in text
    assert "read-only" not in text
    assert "do not create, edit, or delete any file" in text
    assert "git stash create" in text
    assert "git restore --source <snapshot> --worktree" in text
    assert "Remove each untracked file that was not in the first list" in text
    assert "git status --porcelain" not in text
    assert "No blocking finding" not in text
    assert "Return: SATISFIED" not in text


def test_review_step_2_brief_carries_its_criteria_and_resource() -> None:
    text = squash(_planner_outputs()["review step 2"])
    assert "production reliability" in text
    assert "resources/default-conventions.md" in text


def test_post_implementation_review_delegates_to_code_reviewer() -> None:
    text = _executor_outputs()["execution step 4"]
    assert agent_targets(text) == {"code-reviewer"}
    assert "read-only" in text


def test_reconciliation_delegates_to_qa() -> None:
    assert agent_targets(_executor_outputs()["execution step 2"]) == {"qa"}


def test_post_implementation_review_names_both_resources() -> None:
    text = squash(_executor_outputs()["execution step 4"])
    assert "resources/default-conventions.md" in text
    assert "resources/temporal-contamination.md" in text


def test_post_implementation_review_routes_on_blocking_findings() -> None:
    text = _executor_outputs()["execution step 4"]
    assert "If any finding is blocking -> invoke step 5" in text
    assert "If no finding is blocking -> invoke step 6" in text


@pytest.mark.parametrize(
    "path",
    [PLANNER_TEMPLATE, *(REPO_ROOT / root / "SKILL.md" for root in PLANNER_ROOTS)],
    ids=lambda p: str(p.relative_to(REPO_ROOT)),
)
def test_skill_body_falls_back_to_this_session_when_an_agent_is_not_installed(
    path: Path,
) -> None:
    text = path.read_text(encoding="utf-8")
    if path == PLANNER_TEMPLATE:
        assert "{{> host-delegation}}" in text
        return
    assert DELEGATION_MARKER in text
    assert NOT_INSTALLED_FALLBACK in text
    assert "`@agent-X` in the scripts' output means the\n`X` agent" in text


def test_docs_page_says_a_missing_agent_runs_in_this_session() -> None:
    text = squash(PLANNER_DOCS_PAGE.read_text(encoding="utf-8"))
    assert "When a named agent isn't installed, the coordinator runs that step" in text


def test_delegation_form_has_no_mode_line() -> None:
    text = _executor_outputs()["execution step 1"]
    assert "<mode>" not in text


def test_delegation_form_lists_only_real_agents() -> None:
    text = _executor_outputs()["execution step 1"]
    assert "<agent>@agent-[implementer|analyst|qa|code-reviewer]</agent>" in text


def test_qa_reconciliation_runs_sequentially() -> None:
    text = squash(_executor_outputs()["execution step 1"])
    assert "@agent-qa: ALWAYS sequential" in text


def test_issue_resolution_sorts_by_the_review_dispositions() -> None:
    text = squash(_executor_outputs()["execution step 5"])
    assert "blocking -> non-blocking -> polish" in text
    assert "critical -> high" not in text
    assert "production-reliability | project-conformance" not in text


def test_plan_review_brief_defines_its_terms() -> None:
    text = squash(_planner_outputs()["review step 2"])
    assert "CONTEXT FILTER" not in text
    assert "actionability test" not in text
    assert "it names the file or milestone, the change, and the reason" in text


def _all_executor_text() -> str:
    return "\n".join(_executor_outputs().values())


def _error_table_rows() -> dict[str, str]:
    # Severity label in the executor error table -> its Action cell.
    rows = re.findall(
        r"^\s*\|\s*(Critical|High|Medium|Low)\s*\|[^|]*\|\s*([^|]*?)\s*\|\s*$",
        _all_executor_text(),
        flags=re.MULTILINE,
    )
    return dict(rows)


def test_fix_a_bug_routes_to_analyst_then_implementer() -> None:
    text = squash(_all_executor_text())
    if "Fix a bug -> STOP. Delegate to @agent-analyst then @agent-implementer" not in text:
        pytest.fail("fix-a-bug route is not analyst then implementer")


def test_error_table_routes_each_failure_to_a_shipped_agent() -> None:
    rows = _error_table_rows()
    if set(rows) != {"Critical", "High", "Medium", "Low"}:
        pytest.fail(f"error table severities changed: {sorted(rows)}")
    expected = {"Critical": "@agent-analyst", "High": "@agent-implementer", "Medium": "analyst"}
    wrong = {k: rows[k] for k, v in expected.items() if v not in rows[k]}
    if wrong:
        pytest.fail(f"error table rows do not route to a shipped agent: {wrong}")


def test_executor_names_no_removed_debug_agent() -> None:
    text = _all_executor_text()
    if "@agent-debug" in text or re.search(r"\bthen debug\b", text):
        pytest.fail("executor still routes to the removed debug agent")


PLANNER_OWNED_AGENT_NAMES_RE = re.compile(
    r"Agent names in script output\.\*\* `@agent-X` in the scripts' output means the\n`X` agent:"
    r"(?P<body>.*?)\n\n",
    re.DOTALL,
)
HOST_AGENT_DIRS = {
    "Codex": (REPO_ROOT / "src" / "codex" / "agents", ".toml"),
    "Muse Code": (REPO_ROOT / "src" / "muse" / "agents", ".md"),
}


def _agents_named_in_script_output_note() -> set[str]:
    template = PLANNER_TEMPLATE.read_text(encoding="utf-8")
    match = PLANNER_OWNED_AGENT_NAMES_RE.search(template)
    if match is None:
        pytest.fail("planner template has no 'Agent names in script output' paragraph")
    return set(re.findall(r"`([a-z][a-z0-9-]+)`", match.group("body")))


def _unshipped_agent_note() -> str:
    template = PLANNER_TEMPLATE.read_text(encoding="utf-8")
    match = re.search(
        r"\*\*Agents some hosts do not install\.\*\*(?P<body>.*?)\n\n", template, re.DOTALL
    )
    if match is None:
        pytest.fail("planner template has no 'Agents some hosts do not install' paragraph")
    return squash(match.group("body"))


@pytest.mark.parametrize("host", sorted(HOST_AGENT_DIRS))
def test_planner_names_each_agent_a_host_does_not_ship(host: str) -> None:
    directory, suffix = HOST_AGENT_DIRS[host]
    shipped = {p.stem for p in directory.glob(f"*{suffix}")}
    if not shipped:
        pytest.fail(f"{host} ships no agents at {directory}")
    missing = _agents_named_in_script_output_note() - shipped
    if "analyst" not in missing:
        pytest.fail(f"{host} now ships analyst, so the note is stale")
    note = _unshipped_agent_note()
    if host not in note:
        pytest.fail(f"the note does not name {host}")
    for name in sorted(missing):
        if f"`{name}`" not in note:
            pytest.fail(f"{name} is not shipped on {host} and the note omits it")


def test_planner_page_names_each_agent_no_host_ships() -> None:
    shipped = [
        {p.stem for p in directory.glob(f"*{suffix}")}
        for directory, suffix in HOST_AGENT_DIRS.values()
    ]
    expected = _agents_named_in_script_output_note().difference(*shipped)
    page = squash((REPO_ROOT / "docs" / "skills" / "planner.md").read_text(encoding="utf-8"))
    match = re.search(r"Codex and Muse Code don't install (?P<body>.*?) because", page)
    if match is None:
        pytest.fail("docs/skills/planner.md has no 'Codex and Muse Code don't install' sentence")
    named = set(re.findall(r"`([a-z][a-z0-9-]+)`", match.group("body")))
    if named != expected:
        pytest.fail(f"planner page names {sorted(named)}, the hosts lack {sorted(expected)}")
