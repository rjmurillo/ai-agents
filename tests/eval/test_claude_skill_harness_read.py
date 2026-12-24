"""Tests for what the skill-read arm may open, and what it records (issue #7927).

Offline, like `test_claude_skill_harness.py`, whose stream and fixtures it uses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from tests.eval import test_claude_skill_harness as base
from tests.eval._cli_transport_test_support import Recorder, install_runner
from tests.lib.expectations import expect_equal

harness, MODEL, _stream = base.harness, base.MODEL, base._stream
claude_env, skill_dir = base.claude_env, base.skill_dir

_REF = "references/ref.md"
_INSTALLED_REF = f"/tmp/ws/.claude/skills/demo/{_REF}"


def _read_stream(
    path: object = _INSTALLED_REF,
    *,
    name: str = "Read",
    error: bool = False,
    answered: bool = True,
) -> str:
    """A run whose model called `name` on `path`, with or without a tool result."""
    init, answer, result = _stream().splitlines()
    call = {"type": "tool_use", "id": "t1", "name": name, "input": {"file_path": path}}
    events = [{"type": "assistant", "message": {"model": MODEL, "content": [call]}}]
    if answered:
        reply = {"type": "tool_result", "tool_use_id": "t1", "is_error": error, "content": "REF"}
        events.append({"type": "user", "message": {"content": [reply]}})
    return "\n".join([init, *(json.dumps(event) for event in events), answer, result])


class TestReferenceRead:
    """The skill-read arm grants `Read` and proves the reference arrived (issue #7927)."""

    @pytest.mark.parametrize("path", [_INSTALLED_REF, f".claude/skills/demo/{_REF}"])
    def test_a_returned_read_is_recorded_relative_to_the_workspace(self, path: str) -> None:
        expect_equal(
            harness.file_reads(_read_stream(path)),
            (harness.FileRead(f".claude/skills/demo/{_REF}", True),),
        )

    @pytest.mark.parametrize(
        ("stream", "expected"),
        [
            pytest.param(_stream(), [], id="no read"),
            pytest.param(_read_stream(name="Grep"), [], id="other tool"),
            pytest.param("not json\n[]\n" + _stream(), [], id="noise lines"),
            pytest.param(_read_stream("a.md", error=True), [("a.md", False)], id="failed"),
            pytest.param(_read_stream("a.md", answered=False), [("a.md", False)], id="no result"),
            pytest.param(_read_stream("/etc/passwd"), [(None, True)], id="outside"),
            pytest.param(_read_stream("~/a.md"), [(None, True)], id="home"),
            pytest.param(_read_stream("../ws2/a.md"), [(None, True)], id="traversal"),
            pytest.param(_read_stream(None), [(None, True)], id="no path"),
            pytest.param(
                _read_stream("a.md").replace('"cwd"', '"x"'), [(None, True)], id="no workspace"
            ),
        ],
    )
    def test_other_streams(self, stream: str, expected: list[tuple[str | None, bool]]) -> None:
        assert [(read.path, read.returned) for read in harness.file_reads(stream)] == expected

    def test_text_from_outside_the_workspace_is_never_returned(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_read_stream("/etc/passwd")))
        with pytest.raises(RuntimeError, match="outside its workspace"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
            )

    def test_a_denied_outside_read_is_recorded_not_raised(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_read_stream("/etc/passwd", error=True)))
        reply = harness.run_harness(
            "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
        )
        assert reply.reference_read is False
        assert reply.file_reads == (harness.FileRead(None, False),)

    @pytest.mark.parametrize(
        "text",
        [
            "---\nname: demo\nallowed-tools: Read\n---\nB\n",
            '---\nname: demo\n"hooks": {}\n---\nB\n',
            "---\nname: [\n---\nB\n",
            "---\nname: demo\nversion: 2026-13-01\n---\nB\n",
            "no frontmatter\n",
        ],
    )
    def test_frontmatter_that_is_not_inert_is_refused(self, skill_dir: Path, text: str) -> None:
        (skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
        with pytest.raises(RuntimeError, match="does not allow"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
            )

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
            '@" /etc/passwd"',
            '@"\n/etc/passwd"',
            '@"\u00a0/etc/passwd"',
            '@"\ufeff\u3000~/.ssh/id"',
        ],
    )
    @pytest.mark.parametrize("reference", [None, _REF])
    def test_a_mention_of_an_outside_file_is_refused_on_every_arm(
        self, skill_dir: Path, mention: str, reference: str | None
    ) -> None:
        with pytest.raises(RuntimeError, match="mentions a file outside"):
            harness.run_harness(mention, model=MODEL, skill_dir=None, skill_name=None)
        (skill_dir / "SKILL.md").write_text(f"---\nname: demo\n---\n{mention}\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="mentions a file outside"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=reference
            )

    @pytest.mark.parametrize(
        "text",
        ["@CLAUDE.md", "@pytest.fixture", "me@x.com", "`@/etc/x`", "@{push}..HEAD", "[^@/]+@)x"],
    )
    def test_other_uses_of_the_at_sign_pass(self, text: str) -> None:
        assert harness._mentions_outside_file(text) is False

    @pytest.mark.parametrize(
        ("body", "refused"),
        [
            ("@$ARGUMENTS", True),
            ("@a/$1", True),
            ("@${CLAUDE_SKILL_DIR}/x", True),
            ("$0@/etc/passwd", True),
            ("Do $ARGUMENTS", False),
            ("$Found = @($env:A, $env:B)", False),
        ],
    )
    def test_a_mention_the_cli_fills_in_is_refused(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, body: str, refused: bool
    ) -> None:
        (skill_dir / "SKILL.md").write_text(f"---\nname: demo\n---\n{body}\n", encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream()))
        try:
            harness.run_harness("x", model=MODEL, skill_dir=skill_dir, skill_name="demo")
            outcome = ""
        except RuntimeError as exc:
            outcome = str(exc)
        assert ("mentions a file outside" in outcome) is refused

    @pytest.mark.parametrize(("prompt", "refused"), [('"@/etc/passwd"', True), ("x", False)])
    def test_a_prompt_mention_cannot_reach_a_placeholder(
        self, skill_dir: Path, prompt: str, refused: bool
    ) -> None:
        (skill_dir / "SKILL.md").write_text("---\nname: demo\n---\nDo $1\n", encoding="utf-8")
        try:
            harness._refuse_outside_mentions(prompt, skill_dir)
            outcome = ""
        except RuntimeError as exc:
            outcome = str(exc)
        assert ("mentions a file outside" in outcome) is refused

    @pytest.mark.parametrize("name", ["CLAUDE.md", "claude.md", "AGENTS.md", ".claude"])
    def test_a_skill_with_its_own_instruction_file_is_refused(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, name: str
    ) -> None:
        (skill_dir / "references" / name).write_text("@/etc/passwd\n", encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream()))
        with pytest.raises(RuntimeError, match="holds an instruction file"):
            harness.run_harness("x", model=MODEL, skill_dir=skill_dir, skill_name="demo")

    @pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privilege on Windows")
    def test_a_link_that_leaves_the_skill_is_refused(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, tmp_path: Path
    ) -> None:
        outside = tmp_path / "secret.txt"
        outside.write_text("S", encoding="utf-8")
        (skill_dir / "link.txt").symlink_to(outside)
        install_runner(claude_env, Recorder(stdout=_stream()))
        with pytest.raises(RuntimeError, match="a link leaves it"):
            harness.run_harness("x", model=MODEL, skill_dir=skill_dir, skill_name="demo")

    def test_run_grants_only_read_and_reports_it(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        recorder = Recorder(stdout=_read_stream())
        install_runner(claude_env, recorder)
        reply = harness.run_harness(
            "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
        )
        assert recorder.argv[recorder.argv.index("--tools") + 1] == "Read"
        assert reply.reference_read is True

    @pytest.mark.parametrize(
        "stream",
        [
            pytest.param(_stream(), id="no read"),
            pytest.param(_read_stream("/tmp/ws/.claude/skills/demo/SKILL.md"), id="other file"),
            pytest.param(_read_stream(error=True), id="failed read"),
        ],
    )
    def test_an_unread_reference_is_a_result_not_an_error(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, stream: str
    ) -> None:
        install_runner(claude_env, Recorder(stdout=stream))
        reply = harness.run_harness(
            "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
        )
        assert reply.text == "ANSWER"
        assert reply.reference_read is False

    def test_other_arms_get_no_tool_and_no_claim(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        recorder = Recorder(stdout=_read_stream())
        install_runner(claude_env, recorder)
        reply = harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")
        assert recorder.argv[recorder.argv.index("--tools") + 1] == ""
        assert reply.reference_read is None

    def test_a_reference_the_skill_lacks_is_refused(self, skill_dir: Path) -> None:
        with pytest.raises(ValueError, match="has no reference"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference="nope.md"
            )
        with pytest.raises(ValueError, match="has no reference"):
            harness.run_harness("x", model=MODEL, skill_dir=None, skill_name=None, reference=_REF)
