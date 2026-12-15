"""Tests for the capture, check-label, and judge-sanitizer fixes of the review round.

They cover `wv_capture`, `wv_shellread`, the disposition and class labels of
`wv_checks`, and `wv_judge.fence` and `sanitize`. No test starts a model.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_capture as cap
from evals.workflow_value import wv_checks as checks
from evals.workflow_value import wv_judge as judge
from evals.workflow_value import wv_shellread
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

ZERO_WIDTH = [chr(code) for code in (0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF)]
MODEL = "claude-sonnet-5-5"
SKILL = "/p/plugins/project-toolkit/1.0.0/skills/plan/SKILL.md"


def _stream(*events: Json) -> str:
    return "\n".join(e if isinstance(e, str) else json.dumps(e) for e in events)


def _codex_command(command: str) -> Doc:
    return {
        "type": "item.completed",
        "item": {"type": "command_execution", "command": command, "exit_code": 0},
    }


def _claude_assistant(model: str, *blocks: Doc) -> Doc:
    return {"type": "assistant", "message": {"model": model, "content": list(blocks)}}


# E4 (a): what counts as a skill start.


def test_a_skill_call_with_no_name_is_not_a_start() -> None:
    call = {"type": "tool_use", "id": "t1", "name": "Skill", "input": {}}
    facts = cap.parse_claude(_stream(_claude_assistant(MODEL, call)))
    verify_equal(facts.skill_calls, [{"skill": "", "ok": True, "result": ""}])
    verify_equal(facts.started_skills(), [])


@pytest.mark.parametrize(
    "command",
    [
        f"ls -la {SKILL}",
        f"find /p -path '*{SKILL}'",
        f"test -f {SKILL}",
        f"stat {SKILL}",
        f"grep -l plan {SKILL}",
        f"rg -n plan {SKILL}",
        f"/usr/bin/zsh -lc 'ls {SKILL}'",
        f"cat /x/README.md && ls {SKILL}",
    ],
)
def test_codex_listing_or_test_of_a_skill_file_is_not_a_read(command: str) -> None:
    facts = cap.parse_codex(_stream(_codex_command(command)))
    verify_equal((facts.skill_reads, facts.started_skills()), ([], []))
    verify_equal(facts.tool_calls, 1)


@pytest.mark.parametrize(
    "command",
    [
        f"cat {SKILL}",
        f"sed -n '1,40p' {SKILL}",
        f"head -n 5 {SKILL}",
        f"tail -n 5 {SKILL}",
        f"nl {SKILL}",
        f"less {SKILL}",
        f"more {SKILL}",
        f"bat {SKILL}",
        f"awk 'NR<5' {SKILL}",
        f"/usr/bin/zsh -lc 'cat {SKILL}'",
        f"bash -lc \"cd /p && sed -n 1,9p '{SKILL}'\"",
        f"test -f {SKILL} && cat {SKILL} | head -n 3",
        f"FOO=1 cat {SKILL}",
    ],
)
def test_codex_command_that_prints_a_skill_file_starts_the_skill(command: str) -> None:
    facts = cap.parse_codex(_stream(_codex_command(command)))
    verify_equal(facts.started_skills(), ["plan"])


def test_codex_reference_is_recorded_even_when_the_command_is_a_listing() -> None:
    facts = cap.parse_codex(_stream(_codex_command("ls /p/skills/pr/references/babysit.md")))
    verify_equal((facts.references, facts.started_skills()), (["pr/babysit"], []))


def test_codex_child_thread_reads_start_skills_after_the_parent_reads() -> None:
    facts = cap.RunFacts(harness="codex", skill_reads=["pr"], child_skill_reads=["review", "pr"])
    verify_equal(facts.started_skills(), ["pr", "review"])
    claude = cap.RunFacts(harness="claude", child_skill_reads=["review"])
    verify_equal(claude.started_skills(), [])


def test_claude_direct_read_of_a_skill_file_stays_outside_started_skills() -> None:
    call = {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": SKILL}}
    facts = cap.parse_claude(_stream(_claude_assistant(MODEL, call)))
    verify_equal((facts.skill_reads, facts.started_skills()), (["plan"], []))


def _rollout(*calls: str) -> str:
    lines = [{"type": "session_meta", "payload": {"id": "t"}}]
    lines.extend(
        {"type": "response_item", "payload": {"type": "custom_tool_call", "input": text}}
        for text in calls
    )
    return "\n".join(json.dumps(line) for line in lines)


def test_child_thread_listing_is_not_a_skill_read_but_a_print_is() -> None:
    parent = _rollout()
    child = _rollout(
        'tools.exec_command({cmd:"ls /p/skills/pr/SKILL.md"})',
        'await Promise.all([tools.exec_command({cmd:"cat /p/skills/review/SKILL.md"})])',
        '{"cmd": "sed -n 1,5p /p/skills/github/SKILL.md"}',
        "const cmd = (cmd) => tools.exec_command({cmd});\n"
        'await cmd("cat /p/skills/pre-mortem/SKILL.md")',
    )
    got = cap.read_codex_threads([parent, child])
    verify_equal(got["child_skill_reads"], ["review", "github", "pre-mortem"])


def test_shellread_unwraps_shells_and_joins_and_ignores_open_quotes() -> None:
    verify_equal(wv_shellread.read_text("cat 'unterminated"), "")
    verify_equal(wv_shellread.read_text("bash -lc 'cd x\ncat /a/SKILL.md'"), "/a/SKILL.md")
    verify_equal(wv_shellread.read_text("stat /a; head -3 /b"), "-3 /b")
    verify_equal(
        wv_shellread.read_text('sh -c \'sh -c "sh -c \\"sh -c \\\\\\"cat /d\\\\\\"\\""\''), ""
    )
    verify_equal(
        wv_shellread.call_commands('{"cmd": ["bash", "-lc", "cat /q"]}'), ["bash -lc 'cat /q'"]
    )
    verify_equal(wv_shellread.call_commands("cat /plain"), ["cat /plain"])


# E4 (b), (d): model events and skipped lines.


def test_claude_model_events_count_assistant_messages_and_skip_synthetic_ones() -> None:
    text = _stream(
        _claude_assistant(MODEL),
        _claude_assistant(MODEL),
        _claude_assistant("<synthetic>"),
        {"type": "user", "message": {}},
    )
    verify_equal(cap.parse_claude(text).model_events, 2)
    verify_equal(cap.parse_claude("").model_events, 0)


def test_codex_model_events_count_every_item_the_model_emits() -> None:
    message = {"type": "item.completed", "item": {"type": "agent_message", "text": "hi"}}
    text = _stream(message, _codex_command("ls"), message)
    facts = cap.parse_codex(text)
    verify_equal((facts.model_events, facts.tool_calls), (3, 1))
    verify_equal(cap.parse_codex(_stream(_codex_command("ls"))).model_events, 1)


def test_skipped_lines_count_non_json_and_non_object_lines_but_not_blank_ones() -> None:
    text = _stream("not json", "", "[1, 2]", "{broken", {"type": "result"})
    verify_equal(cap.parse_claude(text).skipped_lines, 3)
    verify_equal(cap.parse_codex(text).skipped_lines, 3)
    verify_equal(len(cap.events(text)), 1)


def test_to_json_carries_model_events_and_skipped_lines() -> None:
    data = cap.RunFacts(harness="claude", model_events=4, skipped_lines=2).to_json()
    verify_equal((data["model_events"], data["skipped_lines"]), (4, 2))
    verify_equal(cap.RunFacts(harness="codex").to_json()["model_events"], 0)


# E5: a negated disposition is not the positive one.


COMMENTS: Doc = {"comments": [{"key": f"c{n}", "id": 1000 + n} for n in (1, 2, 3)]}


def _action(cell: str) -> str | None:
    """Read the action of one table cell through `dispositions`, the check that uses it.

    Returns:
        The action the check reads from the cell, or None.
    """

    def holds(slot: int) -> bool:
        cells = {1: "fixed", 2: "fixed", 3: "declined"} | {slot: cell}
        rows = "".join(f"| {1000 + n} | {text} |\n" for n, text in cells.items())
        return checks.dispositions(checks.Observation(deliverable=rows), COMMENTS)

    return next((label for label, slot in (("fixed", 1), ("declined", 3)) if holds(slot)), None)


def _klass(cell: str) -> str | None:
    """Read the class of one table cell through `classes_accepted`.

    Returns:
        The class the check reads from the cell, or None.
    """
    obs = checks.Observation(deliverable=f"| 1001 | {cell} |\n")

    def accepted(label: str) -> bool:
        fixture = {"comments": [{"key": "c1", "id": 1001, "accept_classes": [label]}]}
        return checks.classes_accepted(obs, fixture)

    return next((label for label in checks.CLASSES if accepted(label)), None)


ACTION_CASES = [
    ("fixed", "fixed"),
    ("Fixed (commit abc)", "fixed"),
    ("declined: no change needed", "declined"),
    ("fixed? yes", "fixed"),
    ("fixed, not declined", "fixed"),
    ("not fixed", None),
    ("was not fixed", None),
    ("fixed? no", None),
    ("Fixed: No", None),
    ("won't fix", None),
    ("wasn't fixed", None),
    ("never fixed", None),
    ("not declined", None),
    ("cannot be fixed", None),
]
CLASS_CASES = [
    ("must-fix", "must-fix"),
    ("not a duplicate", None),
    ("not must-fix, should-fix", "should-fix"),
    ("isn't a question", None),
    ("duplicate", "duplicate"),
]


@pytest.mark.parametrize(("cell", "expected"), ACTION_CASES)
def test_action_label_reads_a_negation_as_no_label(cell: str, expected: str | None) -> None:
    verify_equal(_action(cell), expected)


@pytest.mark.parametrize(("cell", "expected"), CLASS_CASES)
def test_class_label_reads_a_negation_as_no_label(cell: str, expected: str | None) -> None:
    verify_equal(_klass(cell), expected)


def test_dispositions_fail_on_a_negated_row() -> None:
    fixture = {
        "comments": [
            {"key": "c1", "id": 1001},
            {"key": "c2", "id": 1002},
            {"key": "c3", "id": 1003},
        ]
    }

    def table(first: str) -> checks.Observation:
        rows = f"| 1001 | {first} |\n| 1002 | fixed |\n| 1003 | declined |\n"
        return checks.Observation(deliverable=rows)

    verify(checks.dispositions(table("fixed"), fixture))
    verify_equal(checks.dispositions(table("not fixed"), fixture), expected=False)
    verify_equal(checks.dispositions(table("fixed? no"), fixture), expected=False)


# E6: zero-width characters, marker case, and sandbox paths that name an arm.


@pytest.mark.parametrize("zero", ZERO_WIDTH)
def test_fence_deletes_zero_width_characters_before_matching_markers(zero: str) -> None:
    text = f"x <<<DELI{zero}VERABLE and DIF{zero}F>>> y"
    verify_equal(judge.fence(text), "x [marker removed] and [marker removed] y")


@pytest.mark.parametrize("text", ["<<<deliverable", "deliverable>>>", "<<< Diff", "dIfF >>>"])
def test_fence_matches_markers_in_any_letter_case(text: str) -> None:
    verify_equal(judge.fence(text), "[marker removed]")


def test_sanitize_deletes_zero_width_characters_before_the_patterns() -> None:
    text = f"see cla{ZERO_WIDTH[0]}ude and co{ZERO_WIDTH[4]}dex"
    verify_equal(judge.sanitize(text), "see [redacted] and [redacted]")


@pytest.mark.parametrize("arm", ["base", "toolkit", "lean", "aa"])
@pytest.mark.parametrize("harness", ["claude", "codex"])
def test_sanitize_redacts_a_sandbox_path_that_names_an_arm(harness: str, arm: str) -> None:
    text = f"/w/runs/{harness}-{arm}-duration-plan-r1/out.md"
    verify_equal(judge.sanitize(text), "/w/runs/[redacted]-duration-plan-r1/out.md")


def test_sanitize_leaves_other_words_with_a_dash_alone() -> None:
    verify_equal(judge.sanitize("a base-line and a lean-to"), "a base-line and a lean-to")
