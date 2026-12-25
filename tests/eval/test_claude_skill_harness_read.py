"""Tests for what a harness child may open, and what it records (issue #7927).

Offline, like `test_claude_skill_harness.py`, whose stream and fixtures it uses.
"""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from tests.eval import test_claude_skill_harness as base
from tests.eval._cli_transport_test_support import Recorder, install_runner
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from _claude_skill_harness import HarnessReply

harness, stream_facts = sys.modules["_claude_skill_harness"], sys.modules["_claude_stream"]
claude_env, skill_dir = base.claude_env, base.skill_dir
PLAIN_STREAM = base._stream(offered=("Read", "Grep"))

REF = "references/ref.md"
INSTALLED = ".claude/skills/demo"
OUTSIDE = "mentions a file outside"


def read_stream(
    path: str | None = f"/sandbox/ws/{INSTALLED}/{REF}", *, name: str = "Read", result: str = "ok"
) -> str:
    init, answer, last = PLAIN_STREAM.splitlines()
    call = {"type": "tool_use", "id": "t1", "name": name, "input": {"file_path": path}}
    lines = [init, json.dumps({"message": {"content": [call]}})]
    if result != "none":
        reply = {"type": "tool_result", "tool_use_id": "t1", "is_error": result == "error"}
        lines.append(json.dumps({"message": {"content": [reply]}}))
    return "\n".join([*lines, answer, last])


# A failed read of the reference, then a successful read of another file.
FAILED_CALL = read_stream(result="error").replace('"t1"', '"t0"').splitlines()[1:3]
OTHER_READ = read_stream(f"{INSTALLED}/SKILL.md").splitlines()
MIXED_STREAM = "\n".join([OTHER_READ[0], *FAILED_CALL, *OTHER_READ[1:]])


def run(skill_dir: Path, prompt: str = "x", reference: str | None = REF) -> HarnessReply:
    return harness.run_harness(
        prompt, model=base.MODEL, skill_dir=skill_dir, skill_name="demo", reference=reference
    )


def write_skill(skill_dir: Path, body: str) -> None:
    (skill_dir / "SKILL.md").write_text(f"---\nname: demo\n---\n{body}\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("stream", "expected"),
    [
        pytest.param(PLAIN_STREAM, [], id="no read"),
        pytest.param(read_stream(name="Grep"), [], id="other tool"),
        pytest.param("not json\n[]\n" + PLAIN_STREAM, [], id="noise lines"),
        pytest.param(read_stream(), [(f"{INSTALLED}/{REF}", True)], id="absolute path"),
        pytest.param(read_stream("a.md"), [("a.md", True)], id="relative path"),
        pytest.param(read_stream("a.md", result="error"), [("a.md", False)], id="failed"),
        pytest.param(read_stream("a.md", result="none"), [("a.md", False)], id="no result"),
        pytest.param(read_stream("/etc/passwd"), [(None, True)], id="outside"),
        pytest.param(read_stream("~/a.md"), [(None, True)], id="home"),
        pytest.param(read_stream("../ws2/a.md"), [(None, True)], id="traversal"),
        pytest.param(read_stream(None), [(None, True)], id="no path"),
        pytest.param(read_stream("a\x00b", result="error"), [(None, False)], id="null byte"),
        pytest.param(read_stream("a\ud800b", result="error"), [(None, False)], id="surrogate"),
        pytest.param(
            MIXED_STREAM,
            [(f"{INSTALLED}/{REF}", False), (f"{INSTALLED}/SKILL.md", True)],
            id="each result matches its own call",
        ),
        pytest.param(read_stream("a.md").replace("cwd", "x"), [(None, True)], id="no workspace"),
    ],
)
def test_every_read_is_listed_with_its_place_and_result(
    stream: str, expected: list[tuple[str | None, bool]]
) -> None:
    expect_equal([tuple(read) for read in stream_facts.file_reads(stream)], expected)


def test_a_malformed_path_is_recorded_as_outside() -> None:
    """The CLI rejects such a call, so the run goes on and the record must hold it."""
    stream = read_stream("a.md", result="error").replace('"a.md"', '["a.md"]')
    reads = stream_facts.file_reads(stream, "/own-temp")
    expect_equal([tuple(read) for read in reads], [(None, False)])


def test_text_from_outside_the_workspace_is_never_returned(
    claude_env: pytest.MonkeyPatch, skill_dir: Path
) -> None:
    install_runner(claude_env, Recorder(stdout=read_stream("/etc/passwd")))
    with pytest.raises(RuntimeError, match="outside its workspace"):
        run(skill_dir)


@pytest.mark.parametrize(
    ("stream", "opened"),
    [
        pytest.param(read_stream(), [True], id="reference"),
        pytest.param(PLAIN_STREAM, [False], id="no read"),
        pytest.param(read_stream(f"{INSTALLED}/SKILL.md"), [False], id="other file"),
        pytest.param(read_stream(result="error"), [False], id="failed read"),
        pytest.param(MIXED_STREAM, [False], id="failed read beside another file"),
        pytest.param(read_stream("/etc/passwd", result="error"), [False], id="denied outside read"),
    ],
)
def test_only_the_returned_reference_counts_as_opened(
    claude_env: pytest.MonkeyPatch, skill_dir: Path, stream: str, opened: list[bool]
) -> None:
    recorder = Recorder(stdout=stream)
    install_runner(claude_env, recorder)
    reply = run(skill_dir)
    expect_equal(recorder.argv[recorder.argv.index("--tools") + 1], "Read")
    expect_equal([reply.reference_read], opened)
    expect_equal(reply.text, "ANSWER")


def test_other_arms_get_no_tool_and_make_no_claim(
    claude_env: pytest.MonkeyPatch, skill_dir: Path
) -> None:
    recorder = Recorder(stdout=read_stream())
    install_runner(claude_env, recorder)
    reply = run(skill_dir, reference=None)
    expect_equal(recorder.argv[recorder.argv.index("--tools") + 1], "")
    expect_equal((reply.reference_read, reply.file_reads), (None, ()))


@pytest.mark.parametrize(
    ("tools", "granted"), [("", "Read"), ("Grep", "Grep,Read"), ("Read,Grep", "Read,Grep")]
)
def test_a_reference_adds_read_under_the_one_read_block(
    claude_env: pytest.MonkeyPatch, skill_dir: Path, tools: str, granted: str
) -> None:
    recorder = Recorder(stdout=read_stream())
    install_runner(claude_env, recorder)
    reply = harness.run_harness(
        "x", model=base.MODEL, skill_dir=skill_dir, skill_name="demo", tools=tools, reference=REF
    )
    expect_equal(recorder.argv, harness.build_argv("claude", base.MODEL, granted))
    expect_equal([reply.reference_read], [True])


def test_a_run_with_read_and_no_reference_lists_its_reads(claude_env: pytest.MonkeyPatch) -> None:
    bare = {"model": base.MODEL, "skill_dir": None, "skill_name": None, "tools": "Read"}
    install_runner(claude_env, Recorder(stdout=read_stream("docs/a.md")))
    reply = harness.run_harness("x", **bare)
    expect_equal((reply.reference_read, reply.file_reads), (None, (("docs/a.md", True),)))
    install_runner(claude_env, Recorder(stdout=read_stream("/etc/passwd")))
    with pytest.raises(RuntimeError, match="outside its workspace"):
        harness.run_harness("x", **bare)


def test_a_reference_the_skill_lacks_is_refused(skill_dir: Path) -> None:
    with pytest.raises(ValueError, match="has no reference"):
        run(skill_dir, reference="nope.md")
    with pytest.raises(ValueError, match="has no reference"):
        harness.run_harness("x", model=base.MODEL, skill_dir=None, skill_name=None, reference=REF)


@pytest.mark.parametrize("prefix", ["./", "../{name}/", "{root}/"])
def test_a_reference_no_read_could_match_is_refused(skill_dir: Path, prefix: str) -> None:
    """Each names the real file, but `reference_read` would then always be False."""
    spelled = prefix.format(name=skill_dir.name, root=skill_dir) + REF
    expect_equal([(skill_dir / spelled).is_file()], [True])
    with pytest.raises(ValueError, match="at a plain relative path"):
        run(skill_dir, reference=spelled)


@pytest.mark.parametrize(
    "text",
    [
        "---\nname: demo\nallowed-tools: Read\n---\nB\n",
        '---\nname: demo\n"hooks": {}\n---\nB\n',
        "---\nname: demo\n? hooks\n---\nB\n",
        "---\n name: demo\n hooks: {}\n---\nB\n",
        "---\nname: a\x85hooks: {}\n---\nB\n",
        "---\nname: a\x85---\nhooks: {}\n---\nB\n",
        "---\nname: demo\nB\n",
        "---\n---\nB\n",
        "no frontmatter\n",
    ],
)
def test_frontmatter_that_is_not_inert_is_refused(skill_dir: Path, text: str) -> None:
    (skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
    with pytest.raises(RuntimeError, match="does not allow"):
        run(skill_dir)


def test_inert_frontmatter_is_accepted(skill_dir: Path) -> None:
    text = "---\r\nname: demo\r\n# note\r\nmetadata:\r\n  hooks: x\r\n\r\n---\r\nB\r\n"
    (skill_dir / "SKILL.md").write_bytes(text.encode())
    expect_equal(harness.frontmatter_error(skill_dir), None)


@pytest.mark.parametrize(
    "mention",
    [
        "@~/.ssh/id",
        "@/etc/passwd",
        "see @../x",
        "@a/../../b",
        "@a@b/../../x",
        '@"/etc/passwd"',
        "@'~/.ssh/id'",
        '@"a b/../../x"',
        "@//etc/passwd",
        "@C:\\secret",
        "@zz @/etc/passwd",
        "`see @/etc/passwd now`",
        "\ufeff@/etc/passwd",
        "_@/etc/passwd",
        "1@/etc/passwd",
        '@" /etc/passwd"',
        '@"\n/etc/passwd"',
        '@"\u00a0/etc/passwd"',
        '@"\ufeff\u3000~/.ssh/id"',
    ],
)
def test_a_mention_of_an_outside_file_is_refused_on_every_arm(
    skill_dir: Path, mention: str
) -> None:
    with pytest.raises(RuntimeError, match=OUTSIDE):
        harness.run_harness(mention, model=base.MODEL, skill_dir=None, skill_name=None)
    write_skill(skill_dir, mention)
    for reference in (None, REF):
        with pytest.raises(RuntimeError, match=OUTSIDE):
            run(skill_dir, reference=reference)


@pytest.mark.parametrize("body", ["@$ARGUMENTS", "@a/$1", "@${CLAUDE_SKILL_DIR}/x"])
def test_a_mention_the_cli_fills_in_is_refused(skill_dir: Path, body: str) -> None:
    write_skill(skill_dir, body)
    with pytest.raises(RuntimeError, match=OUTSIDE):
        run(skill_dir)


def test_a_prompt_mention_cannot_reach_a_placeholder(skill_dir: Path) -> None:
    write_skill(skill_dir, "Do $1")
    with pytest.raises(RuntimeError, match=OUTSIDE):
        run(skill_dir, prompt='"@/etc/passwd"')


@pytest.mark.parametrize(
    "text",
    [
        "@CLAUDE.md",
        "@pytest.fixture",
        "me@x.com",
        "`@/etc/x`",
        "@{push}..HEAD",
        "[^@/]+@)x",
        "Do $ARGUMENTS",
        "$Found = @($env:A, $env:B)",
    ],
)
def test_other_uses_of_the_at_sign_run(
    claude_env: pytest.MonkeyPatch, skill_dir: Path, text: str
) -> None:
    write_skill(skill_dir, text)
    install_runner(claude_env, Recorder(stdout=read_stream()))
    expect(run(skill_dir).reference_read, "the run did not reach the model")


@pytest.mark.parametrize("name", ["CLAUDE.md", "claude.md", "AGENTS.md", ".claude"])
def test_a_skill_with_its_own_instruction_file_is_refused(
    claude_env: pytest.MonkeyPatch, skill_dir: Path, name: str
) -> None:
    (skill_dir / "references" / name).write_text("@/etc/passwd\n", encoding="utf-8")
    install_runner(claude_env, Recorder(stdout=PLAIN_STREAM))
    with pytest.raises(RuntimeError, match="holds an instruction file"):
        run(skill_dir, reference=None)


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privilege on Windows")
def test_a_link_that_leaves_the_skill_is_refused(
    claude_env: pytest.MonkeyPatch, skill_dir: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "secret.txt"
    outside.write_text("S", encoding="utf-8")
    (skill_dir / "link.txt").symlink_to(outside)
    install_runner(claude_env, Recorder(stdout=PLAIN_STREAM))
    with pytest.raises(RuntimeError, match="a link leaves it"):
        run(skill_dir, reference=None)
