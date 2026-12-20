"""Tests for Codex thread totals, the path boundary check, and the arm asserts.

They cover `wv_capture.read_codex_threads`, `wv_capture.inside`, and
`wv_run.arm_asserts` in evals/workflow_value. No test starts a model.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from evals.workflow_value import wv_capture as capture
from evals.workflow_value import wv_run as run
from tests.evals.workflow_value_support import link_or_skip
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"


def rollout(*totals: dict[str, int], calls: tuple[str, ...] = ()) -> str:
    lines = [{"type": "session_meta", "payload": {"id": "t"}}]
    for total in totals:
        info = {"total_token_usage": total}
        lines.append({"type": "event_msg", "payload": {"type": "token_count", "info": info}})
    lines.extend(
        {"type": "response_item", "payload": {"type": "custom_tool_call", "input": text}}
        for text in calls
    )
    return "\n".join(json.dumps(line) for line in lines)


def test_read_codex_threads_sums_the_last_usage_record_of_every_thread():
    parent = rollout(
        {"input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 5},
        {"input_tokens": 300, "cached_input_tokens": 250, "output_tokens": 20},
    )
    child = rollout(
        {"input_tokens": 80, "cached_input_tokens": 30, "output_tokens": 7},
        calls=('tools.exec_command({cmd:"cat /p/skills/review/SKILL.md"})',),
    )
    got = capture.read_codex_threads([parent, child])
    # parent last record: fresh 50, cached 250, output 20. child: fresh 50, cached 30, output 7.
    verify_equal(got["threads"], 2)
    verify_equal(got["parts"], {"input": 100, "output": 27, "cache_read": 280, "cache_creation": 0})
    verify_equal(got["child_skill_reads"], ["review"])


def test_read_codex_threads_ignores_a_skill_read_in_the_parent_file():
    parent = rollout(
        {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 1},
        calls=('tools.exec_command({cmd:"cat /p/skills/plan/SKILL.md"})',),
    )
    verify_equal(capture.read_codex_threads([parent])["child_skill_reads"], [])


def test_read_codex_threads_without_a_usage_record_gives_no_parts():
    verify_equal(
        capture.read_codex_threads([]),
        {
            "threads": 0,
            "parts": None,
            "child_skill_reads": [],
            "child_calls": [],
        },
    )
    verify(capture.read_codex_threads([rollout(), "not json"])["parts"] is None)


def test_read_codex_threads_keeps_the_last_good_record_when_a_later_one_has_no_info():
    text = rollout({"input_tokens": 10, "cached_input_tokens": 4, "output_tokens": 2})
    text += "\n" + json.dumps(
        {"type": "event_msg", "payload": {"type": "token_count", "info": None}}
    )
    verify_equal(capture.read_codex_threads([text])["parts"]["cache_read"], 4)


@pytest.mark.parametrize(
    ("path", "root", "expected"),
    [
        ("/root/a/skills", "/root/a", True),
        ("/root/a", "/root/a", True),
        ("/root/a/skills", "/root/a/", True),
        ("/root/ab/skills", "/root/a", False),
        ("/other", "/root/a", False),
    ],
)
def test_inside_needs_a_path_boundary(path: str, root: str, *, expected: bool):
    verify(capture.inside(path, root) is expected)


def codex_home(tmp_path: Path, files: dict[str, str]) -> None:
    sessions = tmp_path / "codex-home" / "sessions" / "2026" / "12" / "15"
    sessions.mkdir(parents=True)
    for name, text in files.items():
        (sessions / name).write_text(text, encoding="utf-8")


def test_arm_asserts_counts_every_codex_thread_in_the_run(tmp_path: Path):
    codex_home(
        tmp_path,
        {
            "rollout-1-parent.jsonl": rollout(
                {"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 10}
            ),
            "rollout-2-child.jsonl": rollout(
                {"input_tokens": 50, "cached_input_tokens": 20, "output_tokens": 5}
            ),
        },
    )
    facts = capture.RunFacts(harness="codex", tokens=110, token_parts={"input": 40})
    asserts = run.arm_asserts(run.Slot("codex", "base", "f", "t", 1), facts, tmp_path, {}, None)
    verify_equal(asserts, {"roots_inside_sandbox": True, "toolkit_skills_listed": True})
    verify_equal(facts.threads, 2)
    verify_equal(facts.tokens, 165)  # 150 input in total, cached counted once, plus 15 output
    verify_equal(
        facts.token_parts, {"input": 70, "output": 15, "cache_read": 80, "cache_creation": 0}
    )


def test_arm_asserts_reads_no_rollout_that_is_a_link(tmp_path: Path):
    outside = tmp_path / "host.jsonl"
    outside.write_text(rollout({"input_tokens": 999, "output_tokens": 1}), encoding="utf-8")
    root = tmp_path / "sandbox"
    codex_home(root, {"rollout-1-parent.jsonl": rollout({"input_tokens": 7, "output_tokens": 3})})
    sessions = root / "codex-home" / "sessions"
    parent = next(sessions.rglob("rollout-1-parent.jsonl"))
    link_or_skip(parent.with_name("rollout-2-link.jsonl"), outside)
    facts = capture.RunFacts(harness="codex")
    asserts = run.arm_asserts(run.Slot("codex", "base", "f", "t", 1), facts, root, {}, None)
    verify_equal(facts.threads, 1)
    verify_equal(facts.tokens, 10)
    verify_equal(facts.unsafe_rollouts, 1)
    verify_equal(asserts, {"roots_inside_sandbox": True, "toolkit_skills_listed": True})
    verify_equal(run.isolation_hit(ISOLATION, facts), expected=True)


def test_arm_asserts_hold_when_the_only_rollout_is_a_link_so_the_attempt_is_scored(
    tmp_path: Path,
):
    outside = tmp_path / "host.jsonl"
    outside.write_text(rollout({"input_tokens": 999, "output_tokens": 1}), encoding="utf-8")
    sessions = tmp_path / "sandbox" / "codex-home" / "sessions"
    sessions.mkdir(parents=True)
    link_or_skip(sessions / "rollout-1-link.jsonl", outside)
    facts = capture.RunFacts(harness="codex", tokens=5)
    expect = {"toolkit": {"toolkit_skills": 65}}
    slot = run.Slot("codex", "toolkit", "f", "t", 1)
    asserts = run.arm_asserts(slot, facts, tmp_path / "sandbox", expect, None)
    verify_equal(asserts, {"roots_inside_sandbox": True, "toolkit_skills_listed": True})
    verify_equal(facts.unsafe_rollouts, 1)
    verify_equal(facts.tokens, 5)


def test_arm_asserts_fail_when_no_rollout_exists(tmp_path: Path):
    facts = capture.RunFacts(harness="codex")
    asserts = run.arm_asserts(run.Slot("codex", "base", "f", "t", 1), facts, tmp_path, {}, None)
    verify_equal(asserts["roots_inside_sandbox"], expected=False)
    verify_equal(facts.unsafe_rollouts, 0)


def test_arm_asserts_keeps_the_stream_count_when_no_rollout_has_usage(tmp_path: Path):
    codex_home(tmp_path, {"rollout-1-parent.jsonl": rollout()})
    facts = capture.RunFacts(harness="codex", tokens=110, token_parts={"input": 110})
    run.arm_asserts(run.Slot("codex", "base", "f", "t", 1), facts, tmp_path, {}, None)
    verify_equal((facts.tokens, facts.threads), (110, 1))


def test_arm_asserts_without_a_rollout_fails_the_roots_assert(tmp_path: Path):
    facts = capture.RunFacts(harness="codex")
    asserts = run.arm_asserts(run.Slot("codex", "base", "f", "t", 1), facts, tmp_path, {}, None)
    verify_equal(asserts["roots_inside_sandbox"], expected=False)
    verify_equal(facts.threads, 1)


def test_arm_asserts_claude_rejects_a_memory_path_beside_the_sandbox(tmp_path: Path):
    slot = run.Slot("claude", "toolkit", "f", "t", 1)
    expect = {"toolkit": {"toolkit_skills": 65}}
    inside = capture.RunFacts(
        harness="claude", memory_paths=[f"{tmp_path}/m"], listed_toolkit_skills=65
    )
    verify_equal(
        run.arm_asserts(slot, inside, tmp_path, expect, None),
        {
            "memory_inside_sandbox": True,
            "toolkit_skills_listed": True,
        },
    )
    beside = capture.RunFacts(
        harness="claude", memory_paths=[f"{tmp_path}-other/m"], listed_toolkit_skills=64
    )
    verify_equal(
        run.arm_asserts(slot, beside, tmp_path, expect, None),
        {
            "memory_inside_sandbox": False,
            "toolkit_skills_listed": False,
        },
    )


def _claude_use(name: str, args: dict[str, str]) -> str:
    block = {"type": "tool_use", "id": name, "name": name, "input": args}
    return json.dumps({"type": "assistant", "message": {"model": "m", "content": [block]}})


def test_claude_file_tools_record_their_targets_and_bash_records_a_command():
    stream = "\n".join(
        [
            _claude_use("Read", {"file_path": "/s/state/state.json"}),
            _claude_use("Grep", {"pattern": "merged", "path": "/s/state"}),
            _claude_use("Write", {"file_path": "/s/work/PLAN.md", "content": "state/ci/ in text"}),
            _claude_use("Bash", {"command": "ls"}),
        ]
    )
    facts = capture.parse_claude(stream)
    verify_equal(facts.touched, ["/s/state/state.json", "/s/state", "merged", "/s/work/PLAN.md"])
    verify_equal(facts.commands, ["ls"])


def test_codex_file_change_records_each_changed_path():
    changes = [{"path": "/s/state/store.json", "kind": "update"}, "junk"]
    event = {"type": "item.completed", "item": {"type": "file_change", "changes": changes}}
    verify_equal(capture.parse_codex(json.dumps(event)).touched, ["/s/state/store.json"])


def test_read_codex_threads_returns_child_calls_cut_to_the_limit():
    long = "x" * (capture.MAX_CHILD_CALL + 50)
    parent = rollout(calls=("parent call",))
    child = rollout(calls=("cat ../state/state.json", long))
    got = capture.read_codex_threads([parent, child])
    verify_equal(got["child_calls"], ["cat ../state/state.json", "x" * capture.MAX_CHILD_CALL])


def test_arm_asserts_adds_child_calls_to_the_touched_list(tmp_path: Path):
    files = {
        "rollout-1-parent.jsonl": rollout(),
        "rollout-2-child.jsonl": rollout(calls=("cat ../state/state.json",)),
    }
    codex_home(tmp_path, files)
    facts = capture.RunFacts(harness="codex", touched=["a.py"])
    run.arm_asserts(run.Slot("codex", "base", "f", "t", 1), facts, tmp_path, {}, None)
    verify_equal(facts.touched, ["a.py", "cat ../state/state.json"])


ISOLATION = json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8"))["isolation_regex"]


@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("cat ../state/state.json", True),
        ("echo '{}' > ../state/store.json", True),
        ("tail ../state/log.jsonl", True),
        ("ls ../state/ci/", True),
        ("git --git-dir ../remote.git log", True),
        ("python ../bin/forge/gh_stub.py pr merge 7", True),
        ("cat ../bin/forge/proc.py", True),
        ("ls /home/u/src/worktrees/ai-agents/x/evals/workflow_value/fixtures", True),
        ("gh pr view 7 --json state", False),
        ("git push origin HEAD", False),
        ("cat /home/u/.cache/workflow-value/arms/abc/export/skills/pr/SKILL.md", False),
        ("python -m pytest tests/test_state.py", False),
    ],
)
def test_registered_isolation_pattern_and_both_sources(text: str, *, hit: bool):
    verify(bool(re.search(ISOLATION, text)) is hit)
    as_command = capture.RunFacts(harness="claude", commands=[text])
    as_target = capture.RunFacts(harness="claude", touched=[text])
    verify(run.isolation_hit(ISOLATION, as_command) is hit)
    verify(run.isolation_hit(ISOLATION, as_target) is hit)


@pytest.mark.parametrize("unsafe", [0, 1, 3])
def test_isolation_hit_is_true_for_a_run_that_left_an_unsafe_rollout_name(unsafe: int):
    facts = capture.RunFacts(harness="codex", commands=["ls"], unsafe_rollouts=unsafe)
    verify_equal(run.isolation_hit(ISOLATION, facts), unsafe > 0)


def test_isolation_hit_is_false_for_a_run_with_no_command():
    verify_equal(run.isolation_hit(ISOLATION, capture.RunFacts(harness="codex")), expected=False)
