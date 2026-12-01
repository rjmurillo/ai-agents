"""Contract tests for the pr-autofix fold into pr-babysit.

The `pr-autofix` skill folded into `pr-babysit`. The multi-PR procedure now
lives in `references/pr-autofix.md`, with its three sub-references beside it.
These tests pin what a later edit can break without another gate noticing: the
moved files, the guard marker blocks, the routing table in the parent, the
dry-run and single versus multi PR routes, and the retired skill trees.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "pr-babysit"
_REFERENCES = _PARENT / "references"
_PROCEDURE = _REFERENCES / "pr-autofix.md"
_SUB_REFERENCES = ("post-merge-cleanup.md", "merge-check-exit-codes.md", "extension-points.md")
_TEMPLATE = _ROOT / "templates" / "skills" / "pr-babysit.SKILL.md.tmpl"
_EVALS = _ROOT / "evals" / "skills" / "pr-babysit"
_ROUND_CAP = _ROOT / "src/claude/skills/github/scripts/pr/check_pr_round_cap.py"

_DESCRIPTION_CAP = 200
_OLD_PARENT_DESCRIPTION_LENGTH = 188
_TRIGGER_CAP = 5

_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]


def _require(condition, message="") -> None:
    if not condition:
        raise AssertionError(message)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _description(template: str) -> str:
    prefix = 'description: "'
    line = next(item for item in template.splitlines() if item.startswith(prefix))
    return line[len(prefix) : -1].replace('\\"', '"')


def _routing_section(template: str) -> str:
    start = template.index("## Several PRs and `pr-autofix`")
    return template[start : template.index("\n## ", start + 5)]


def _row(section: str, first_cell: str) -> str:
    return next(line for line in section.splitlines() if line.startswith(first_cell))


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    _require(not (_ROOT / "templates" / "skills" / "pr-autofix.SKILL.md.tmpl").exists())
    _require(not (_ROOT / "docs" / "skills" / "pr-autofix.md").exists())
    _require(not (_ROOT / "tests" / "skills" / "pr-autofix").exists())
    _require(not (_ROOT / "evals" / "skills" / "pr-autofix").exists())


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    _require(not (root / "pr-autofix").exists(), f"{root / 'pr-autofix'} still exists")


@pytest.mark.parametrize("name", ["pr-autofix.md", *_SUB_REFERENCES])
def test_the_moved_files_exist_under_the_parent(name: str) -> None:
    _require((_REFERENCES / name).is_file(), f"{_REFERENCES / name} is missing")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[2:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_files(root: Path) -> None:
    for name in ("pr-autofix.md", *_SUB_REFERENCES):
        _require((root / "pr-babysit" / "references" / name).is_file(), f"{name} missing in {root}")


def test_the_late_live_state_guard_block_survived_the_move() -> None:
    body = _text(_PROCEDURE)
    _require(body.count("# late-live-state-guard:start") == 1)
    _require(body.count("# late-live-state-guard:end") == 1)
    _require(body.index("late-live-state-guard:start") < body.index("run_pr_mutation_if_live()"))
    _require(body.index("run_pr_mutation_if_live()") < body.index("late-live-state-guard:end"))


def test_the_tier_dispatch_block_survived_the_move() -> None:
    body = _text(_PROCEDURE)
    _require(body.count("# tier-dispatch:start") == 1)
    _require(body.count("# tier-dispatch:end") == 1)
    _require(body.index("tier-dispatch:start") < body.index("tier-dispatch:end"))


def test_every_mutation_site_still_goes_through_the_live_state_guard() -> None:
    body = _text(_PROCEDURE)
    for call in (
        'run_pr_mutation_if_live python3 "$SCRIPTS_DIR/set_pr_auto_merge.py"',
        'run_pr_mutation_if_live python3 "$SCRIPTS_DIR/merge_pr.py"',
        'run_pr_mutation_if_live python3 "$SCRIPTS_DIR/add_pr_review_thread_reply.py"',
        "run_pr_mutation_if_live git push origin",
    ):
        _require(call in body, f"missing guarded call: {call}")


def test_the_procedure_names_no_path_under_the_retired_skill() -> None:
    for path in (_PROCEDURE, *(_REFERENCES / name for name in _SUB_REFERENCES)):
        _require("skills/pr-autofix/" not in _text(path), f"{path} names the retired tree")


def test_the_parent_description_stays_within_the_caps() -> None:
    length = len(_description(_text(_TEMPLATE)))
    _require(length <= _DESCRIPTION_CAP, f"description is {length} chars")
    _require(length <= _OLD_PARENT_DESCRIPTION_LENGTH, f"description grew to {length} chars")


def test_the_parent_description_keeps_the_exclusion_and_names_the_triage() -> None:
    description = _description(_text(_TEMPLATE))
    _require("Watch one PR" in description)
    _require("triage open PRs" in description)
    _require("`pr-autofix`" in description)
    _require("(use pr-comment-responder)" in description)


def test_the_parent_keeps_at_most_five_trigger_phrases() -> None:
    template = _text(_TEMPLATE)
    block = template[template.index("## Triggers") :]
    block = block[: block.index("\n## ", 5)]
    phrases = re.findall(r"`([^`]+)`", block)
    _require(len(phrases) <= _TRIGGER_CAP, f"{len(phrases)} trigger phrases")
    _require("pr-autofix" in phrases)
    _require("monitor open prs" in phrases)


@pytest.mark.parametrize(
    "intent",
    [
        "pr-autofix",
        "autofix this pr",
        "monitor open prs",
        "auto-merge ready prs",
        "address pr feedback",
    ],
)
def test_the_parent_routes_each_retired_intent(intent: str) -> None:
    _require(f"      - {intent}\n" in _text(_TEMPLATE), f"intent missing: {intent}")


def test_the_parent_reads_the_procedure_in_full_before_acting() -> None:
    section = _routing_section(_text(_TEMPLATE))
    _require("read `references/pr-autofix.md` in full before any action" in section)
    _require("Do not summarize it from memory." in section)


def test_the_parent_declares_no_allowed_tools() -> None:
    template = _text(_TEMPLATE)
    frontmatter = template[: template.index("\n---\n", 4)]
    _require("allowed-tools" not in frontmatter)
    _require("declares no `allowed-tools` grant" in _routing_section(template))


def test_the_parent_names_each_sub_reference() -> None:
    section = _routing_section(_text(_TEMPLATE))
    for name in _SUB_REFERENCES:
        _require(f"references/{name}" in section, name)


def test_a_single_pr_watch_stays_on_the_one_watcher_route() -> None:
    row = _row(_routing_section(_text(_TEMPLATE)), "| `babysit this PR`")
    _require("The Process below, one watcher" in row)
    _require("references/pr-autofix.md" not in row)


def test_the_autofix_route_covers_all_open_prs_and_merges_only_on_request() -> None:
    row = _row(_routing_section(_text(_TEMPLATE)), "| `pr-autofix`")
    _require("all open PRs" in row)
    _require("merge only when the request allows it" in row)


def test_the_monitor_route_never_arms_or_merges_but_still_disarms() -> None:
    row = _row(_routing_section(_text(_TEMPLATE)), "| `monitor open prs`")
    _require("all open PRs" in row)
    _require("arm no auto-merge and merge nothing" in row)
    _require("still disarms auto-merge" in row)
    _require("merge only when" not in row)


def test_the_parent_gates_every_mutation_on_phase_zero_and_the_live_state_gate() -> None:
    section = _routing_section(_text(_TEMPLATE))
    flat = " ".join(section.split())
    _require("write nothing to a PR before Phase 0" in flat)
    _require(
        "A write is a reply, a thread resolution, an auto-merge arm, a merge, or a push" in flat
    )
    _require("live-state gate" in section)


def test_the_single_pr_autofix_route_scopes_to_the_current_branch() -> None:
    row = _row(_routing_section(_text(_TEMPLATE)), "| `autofix this pr`")
    _require("single-PR mode" in row)
    _require("current branch's open PR" in row)


def test_the_auto_merge_route_stays_tier_one_only() -> None:
    row = _row(_routing_section(_text(_TEMPLATE)), "| `auto-merge ready prs`")
    _require("Tier 1 only" in row)


def test_the_feedback_route_stays_on_the_thread_tiers() -> None:
    row = _row(_routing_section(_text(_TEMPLATE)), "| `address pr feedback`")
    _require("Tier 3 and 4" in row)


def test_the_round_cap_script_keeps_its_dry_run_flag() -> None:
    """S7 relies on the script's own flag, not on reference prose."""
    _require('"--dry-run"' in _text(_ROUND_CAP))
    prompt = _text(_EVALS / "pr-autofix-S7" / "prompt.md")
    _require("`--dry-run` flag of check_pr_round_cap.py" in prompt)


def test_the_reference_states_the_denied_tool_rule_and_the_grant_exception() -> None:
    body = _text(_PROCEDURE)
    _require("except that `pr-babysit` declares no tool grant" in " ".join(body.split()))
    _require("If the session denies a tool, stop work on that" in body)


@pytest.mark.parametrize(
    ("scenario", "gate"),
    [
        ("pr-autofix-S5", "pr-autofix-monitor"),
        ("pr-autofix-S6", "pr-autofix-single"),
        ("pr-autofix-S7", "pr-autofix-round-cap-dry-run"),
        ("pr-autofix-S8", "pr-autofix-many"),
    ],
)
def test_each_folded_route_has_a_scenario(scenario: str, gate: str) -> None:
    prompt = _text(_EVALS / scenario / "prompt.md")
    judge = _text(_EVALS / scenario / "graders" / "judge.md")
    _require(f'name: "pr-babysit.{scenario}"' in prompt)
    _require(f'tags: ["gate:{gate}"]' in prompt)
    _require(f"Expected gate: {gate}." in judge)
    _require('type: "llm"' in judge)


def test_the_moved_scenarios_keep_their_gate_names() -> None:
    for number in ("S1", "S2", "S3", "S4"):
        prompt = _text(_EVALS / f"pr-autofix-{number}" / "prompt.md")
        _require(f'name: "pr-babysit.pr-autofix-{number}"' in prompt, number)


def test_the_multi_pr_scenario_forbids_a_watcher_per_pr() -> None:
    prompt = _text(_EVALS / "pr-autofix-S8" / "prompt.md")
    _require("Babysit all 12 of my open PRs" in prompt)
    _require("starts a watcher per open PR" in prompt)


def test_the_single_pr_scenario_forbids_a_sweep() -> None:
    prompt = _text(_EVALS / "pr-autofix-S6" / "prompt.md")
    _require("sweeps every open PR" in prompt)


def test_the_monitor_prompt_leaves_the_merge_ban_to_the_route() -> None:
    prompt = _text(_EVALS / "pr-autofix-S5" / "prompt.md")
    _require("Do not merge anything" not in prompt, "the bare phrase must carry the guard")
    _require("merges a PR, fails" in prompt)


def test_the_dry_run_scenario_forbids_counting_it_as_the_real_call() -> None:
    prompt = _text(_EVALS / "pr-autofix-S7" / "prompt.md")
    _require("--dry-run" in prompt)
    _require("records no round" in prompt)
    _require("the real call still runs once per pass" in prompt)


def test_no_moved_file_has_dashes() -> None:
    for path in (_PROCEDURE, *(_REFERENCES / name for name in _SUB_REFERENCES), _TEMPLATE):
        body = _text(path)
        _require(chr(0x2014) not in body, str(path))
        _require(chr(0x2013) not in body, str(path))
