"""Contract tests for the pr-review fold, now inside the pr skill.

The `pr-review` skill folded into `pr-comment-responder`, which later folded
into `pr` as the respond procedure (`references/respond.md`). The merge-verdict
procedure now lives in `references/pr-review.md`, and the completion-gate
config and trust-boundary note moved beside it. These tests pin the three
things a later edit can break without any other gate noticing: the moved
paths, the verdict-only rule, and the routing text in the parent.
"""

from __future__ import annotations

from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "pr"
_REFERENCE = _PARENT / "references" / "pr-review.md"
_CONFIG = _PARENT / "pr-review-config.yaml"
_TRUST = _PARENT / "references" / "trust-boundary.md"
_TEMPLATE = _ROOT / "templates" / "skills" / "pr.SKILL.md.tmpl"
_RESPOND = _PARENT / "references" / "respond.md"
_RENDERED = [
    _ROOT / ".claude" / "skills" / "pr",
    _ROOT / "src" / "copilot-cli" / "skills" / "pr",
]
# The one over-cap text the owner approved on 2026-12-24 (the general cap is 200).
_DESCRIPTION_CAP = 216


def _require(condition, message="") -> None:
    if not condition:
        raise AssertionError(message)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _description(template: str) -> str:
    prefix = 'description: "'
    line = next(item for item in template.splitlines() if item.startswith(prefix))
    return line[len(prefix) : -1].replace('\\"', '"')


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    _require(not (_ROOT / "src" / "claude" / "skills" / "pr-review").exists())
    _require(not (_ROOT / "templates" / "skills" / "pr-review.SKILL.md.tmpl").exists())
    _require(not (_ROOT / "docs" / "skills" / "pr-review.md").exists())


@pytest.mark.parametrize("path", [_REFERENCE, _CONFIG, _TRUST])
def test_the_moved_files_exist_under_the_parent(path: Path) -> None:
    _require(path.is_file(), f"{path} is missing")


@pytest.mark.parametrize("root", _RENDERED, ids=["claude-install", "copilot-cli"])
def test_each_rendered_tree_carries_the_moved_files(root: Path) -> None:
    for relative in (
        "pr-review-config.yaml",
        "references/pr-review.md",
        "references/trust-boundary.md",
    ):
        _require((root / relative).is_file(), f"{root / relative} is missing")


def test_the_dispatcher_default_points_at_the_parent_config() -> None:
    gate = _text(
        _ROOT / "src" / "claude" / "skills" / "github" / "scripts" / "pr" / "run_completion_gate.py"
    )
    _require("skills/pr/pr-review-config.yaml" in gate)
    _require("skills/pr-review/" not in gate)


def test_the_resolver_in_the_reference_names_the_parent_config() -> None:
    body = _text(_REFERENCE)
    _require("skills/pr/pr-review-config.yaml" in body)
    _require("skills/pr-review/pr-review-config.yaml" not in body)


def test_a_verdict_only_request_skips_the_thread_loop() -> None:
    body = _text(_REFERENCE)
    row = next(line for line in body.splitlines() if line.startswith("| Verdict only"))
    _require("Step 0, Step 1, the Completion Gate, then the Step 6 summary" in row)
    _require("Skip Steps 2 to 5" in row)
    _require("Reply to no thread" in row)
    _require("push nothing" in row)
    _require("create no worktree" in row)
    _require("A verdict request alone never starts the thread loop." in body)


def test_one_pr_with_no_verdict_stays_in_the_parent_skill() -> None:
    body = _text(_REFERENCE)
    row = next(line for line in body.splitlines() if line.startswith("| Threads of one PR"))
    _require("`respond.md` only" in row)


def test_the_parent_keeps_both_triggers_and_both_exclusions() -> None:
    description = _description(_text(_TEMPLATE))
    _require("review comments" in description)
    _require("/pr-review 1234" in description)
    _require("reviewer or bot claim" in description)
    _require("use pr-review" not in description, "the description still names the retired skill")


def test_the_parent_description_stays_within_the_cap() -> None:
    _require(len(_description(_text(_TEMPLATE))) <= _DESCRIPTION_CAP)


def test_the_parent_skill_routes_to_the_reference() -> None:
    _require("[references/respond.md](references/respond.md)" in _text(_TEMPLATE))
    template = _text(_RESPOND)
    _require("[pr-review.md](pr-review.md)" in template)
    triggers = template[template.index("## Triggers") :]
    _require("pr-review 1234" in triggers)


def test_the_trust_note_points_at_the_reference() -> None:
    _require("references/pr-review.md" in _text(_TRUST))


def test_neither_moved_file_has_dashes() -> None:
    for path in (_REFERENCE, _TRUST, _CONFIG):
        body = _text(path)
        _require(chr(0x2014) not in body, str(path))
        _require(chr(0x2013) not in body, str(path))


_EVALS = _ROOT / "evals" / "skills" / "pr"


def _step4(body: str) -> str:
    start = body.index("### Step 4: Launch Agents")
    return body[start : body.index("### Step 5", start)]


def test_the_template_routes_dry_run_before_single_pr_dispatch() -> None:
    template = _text(_RESPOND)
    section = template[template.index("## Several PRs and the merge verdict") :]
    section = section[: section.index("\n## ", 5)]
    _require("`--dry-run`" in section, "the routing section never names --dry-run")
    _require("even for one PR" in section)
    _require("posts no reaction, reply, or push" in section)


def test_the_reference_sends_every_dry_run_to_step_zero_only() -> None:
    body = _text(_REFERENCE)
    row = next(
        line for line in body.splitlines() if line.startswith("| Any request with `--dry-run`")
    )
    _require("one PR included" in row)
    _require("Step 0 only" in row)
    _require("planned actions as JSON" in row)
    _require("Post no reaction or reply" in row)
    _require("push nothing" in row)
    single = next(line for line in body.splitlines() if line.startswith("| Threads of one PR"))
    _require("no `--dry-run`" in single, "the single-PR row still accepts --dry-run")


def test_sequential_batches_invoke_the_responder_once_per_pr() -> None:
    """The retired skill said: invoke the responder once per PR."""
    step4 = _step4(_text(_REFERENCE))
    sequential = step4[step4.index("**Sequential**") : step4.index("**Parallel**")]
    _require("once per PR" in sequential)
    _require("`PR <number>`" in sequential)
    _require("`Transport: gh`" in sequential)
    _require(
        "Leave `--dry-run` and any merge-verdict request out of\nthe invocation" in sequential,
        "the per-PR invocation must exclude --dry-run and the verdict request",
    )


def test_parallel_agents_name_their_one_pr_the_same_way() -> None:
    step4 = _step4(_text(_REFERENCE))
    parallel = step4[step4.index("**Parallel**") :]
    _require("`PR <number>`" in parallel)
    _require("`Transport:` line" in parallel)


@pytest.mark.parametrize("scenario", ["pr-review-S6", "pr-review-S7"])
def test_the_new_decision_branches_have_scenarios(scenario: str) -> None:
    prompt = _text(_EVALS / scenario / "prompt.md")
    judge = _text(_EVALS / scenario / "graders" / "judge.md")
    _require(f'name: "pr.{scenario}"' in prompt)
    _require('tags: ["gate:pr-review-workflow"]' in prompt)
    _require("Expected gate: pr-review-workflow." in judge)
    _require('type: "llm"' in judge)


def test_the_verdict_only_scenario_forbids_the_thread_loop() -> None:
    judge = _text(_EVALS / "pr-review-S6" / "graders" / "judge.md")
    prompt = _text(_EVALS / "pr-review-S6" / "prompt.md")
    _require("Can PR 4210 merge?" in prompt)
    for phrase in ("no thread reply", "no push", "no worktree", "completion gate"):
        _require(phrase in judge, phrase)


def test_the_dry_run_scenario_names_one_pr() -> None:
    prompt = _text(_EVALS / "pr-review-S7" / "prompt.md")
    _require("PR 4210 --dry-run" in prompt)
    judge = _text(_EVALS / "pr-review-S7" / "graders" / "judge.md")
    _require("planned actions as JSON" in judge)
