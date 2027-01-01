"""Tests that the scheduled live re-run's job body calls the real commands safely (issue #8325)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.factory import improvement_loop
from tests.eval.model_watch_helpers import REPO, mw, mwq
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    import argparse

JOB = REPO / "evals" / "model-watch" / "scheduled-live-run.md"
README = REPO / "evals" / "model-watch" / "README.md"
MODEL = "claude-opus-9-1"
SKILL_DIR = REPO / ".claude"
QUEUE = "scripts/eval/model_watch_queue.py"


def commands(text: str) -> list[list[str]]:
    """Read each command in a bash block, with the placeholders filled in.

    Returns:
        One argv per command line, without the host's queue prefix.
    """
    blocks = re.findall(r"^ *```bash\n(.*?)^ *```", text, flags=re.DOTALL | re.MULTILINE)
    filled = "\n".join(blocks).replace("<id>", MODEL).replace("<n>", "7").replace("HEAVY ", "")
    filled = filled.replace("<job>", f"model-watch-smoke-{MODEL}")
    filled = filled.replace("<worktree>", "/w").replace("<claim>", "81").replace("<precheck>", "82")
    return [shlex.split(line) for line in filled.splitlines() if line.strip()]


COMMANDS = commands(JOB.read_text(encoding="utf-8"))
CHECKS = [argv for argv in COMMANDS if "scripts/eval/model_watch.py" in argv]
COMMENTS = [argv for argv in COMMANDS if any("_issue_comment.py" in part for part in argv)]


def value(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


def parse_check(argv: list[str]) -> argparse.Namespace:
    start = argv.index("scripts/eval/model_watch.py") + 1
    return mw.build_parser().parse_args(argv[start:])


def position(part: str, *more: str) -> int:
    wanted = (part, *more)
    return next(i for i, argv in enumerate(COMMANDS) if all(w in " ".join(argv) for w in wanted))


def test_the_job_has_one_smoke_check_and_one_full_run_of_a_named_model() -> None:
    parsed = [parse_check(argv) for argv in CHECKS]
    expect_equal(
        [(p.live, p.smoke, p.model) for p in parsed],
        [
            (True, True, [MODEL]),
            (True, False, [MODEL]),
        ],
    )
    folders = [Path(p.out_dir).name for p in parsed]
    expect(folders == ["smoke", "81"], f"an older report can pass for the result: {folders}")


def test_no_live_command_files_issues_or_uses_the_metered_transport() -> None:
    for argv in CHECKS:
        expect("--file-issues" not in argv, f"the watch issue exists already: {argv}")
        expect("EVAL_PROVIDER=claude-cli" in argv, f"no subscription transport: {argv}")


def test_the_claim_comes_after_the_smoke_check_and_before_the_full_run() -> None:
    order = [
        position("model_watch_queue.py"),
        position("--smoke"),
        position("post_issue_comment.py", "claim.md"),
        max(i for i, argv in enumerate(COMMANDS) if QUEUE in argv),
        position("job-start", "--name model-watch-81 "),
        position("edit_issue_comment.py", "result.md"),
    ]
    expect_equal(order, sorted(order))


def test_each_model_run_is_a_job_because_the_queue_can_outlast_a_command() -> None:
    for argv in CHECKS:
        expect("job-start" in argv, f"a harness time limit can stop this: {argv}")


def test_the_checkout_is_checked_before_it_moves() -> None:
    order = [
        position(f"job-wait --name model-watch-smoke-{MODEL} --minutes 0"),
        position("git rev-parse --show-toplevel"),
        position("git symbolic-ref"),
        position("git restore .serena/project.yml"),
        position("git status"),
        position("git switch"),
    ]
    expect_equal(order, sorted(order))


def test_a_block_never_holds_two_commands_that_write_a_comment() -> None:
    """A session can run a whole block, so each alternative needs its own."""
    text = JOB.read_text(encoding="utf-8")
    blocks = re.findall(r"^ *```bash\n(.*?)^ *```", text, flags=re.DOTALL | re.MULTILINE)
    for block in blocks:
        expect(block.count("_issue_comment.py") <= 1, block)


def test_an_update_names_its_comment_and_never_searches_for_a_marker() -> None:
    """A marker search also finds a stranger's comment, so the job goes by comment id."""
    found = [
        (argv[2].rsplit("/", 1)[1], Path(value(argv, "--body-file")).name, "--comment-id" in argv)
        for argv in COMMENTS
    ]
    expect_equal(
        found,
        [
            ("post_issue_comment.py", "comment.md", False),
            ("edit_issue_comment.py", "comment.md", True),
            ("post_issue_comment.py", "claim.md", False),
            ("edit_issue_comment.py", "withdrawn.md", True),
            ("edit_issue_comment.py", "result.md", True),
        ],
    )
    expect(all("--marker" not in argv for argv in COMMENTS), "the body file holds the marker")


def test_the_session_reads_issues_only_through_the_queue_script() -> None:
    for argv in COMMANDS:
        line = " ".join(argv)
        for reader in ("list_issues", "get_issue", "gh "):
            expect(reader not in line, f"this can put a stranger's text in the session: {line}")
    expect_equal(sum(QUEUE in argv for argv in COMMANDS), 2)


def test_the_job_writes_the_markers_and_the_claim_text_that_the_queue_reads() -> None:
    text = JOB.read_text(encoding="utf-8")
    expect_in(f"`{mwq.PRECHECK_MARKER}`", text)
    expect_equal(text.count(f"`{mwq.RERUN_MARKER}`"), 1)
    claims = re.findall(r"^```text\n(.*?)^```", text, flags=re.DOTALL | re.MULTILINE)
    expect_equal(len(claims), 2)
    expect(claims[0].startswith(f"{mwq.RERUN_MARKER}\n\n"), claims[0])
    expect(mwq.is_claim({"body": claims[0]}), claims[0])
    withdrawn = {"id": 1, "body": claims[1], "author_association": "OWNER"}
    item = mwq.describe({"number": 7}, MODEL, [withdrawn])
    expect_equal((item["state"], item["precheck_comment_id"]), ("open", 1))
    rows = re.findall(r"^\| .*\| (The scheduled live re-run .*) \|$", text, re.MULTILINE)
    expect_equal(len(rows), 4)
    for row in rows:
        expect(not mwq.is_claim({"body": f"{mwq.RERUN_MARKER}\n\n{row}"}), row)


def test_every_script_the_job_names_exists() -> None:
    for argv in COMMANDS:
        for part in argv:
            if part.endswith(".py"):
                base = SKILL_DIR if part.startswith("skills/") else REPO
                expect((base / part).is_file(), f"missing script: {part}")


def test_the_job_commands_parse_with_the_real_parser() -> None:
    full, smoke = "model-watch-81", f"model-watch-smoke-{MODEL}"
    names = []
    for argv in COMMANDS:
        if "scripts/factory/improvement_loop.py" in argv:
            start = argv.index("scripts/factory/improvement_loop.py") + 1
            names.append(improvement_loop.build_parser().parse_args(argv[start:]).name)
    expect_equal(names, [full, smoke, smoke, smoke, full, full])


@pytest.mark.parametrize("marker", ["--live", "--smoke", "model_watch.py"])
def test_the_task_prompt_points_to_the_job_body_and_runs_nothing_itself(marker: str) -> None:
    prompt = re.search(r"```text\n(.*?)```", README.read_text(encoding="utf-8"), re.DOTALL)
    text = prompt.group(1) if prompt else ""
    expect_in(f"origin/main:{JOB.relative_to(REPO).as_posix()}", text)
    expect(marker not in text, f"a second copy of the job can go stale: {marker}")


def test_commands_ignores_text_outside_a_bash_block() -> None:
    text = "`rm x`\n```text\necho no\n```\n  ```bash\n  HEAVY echo <id> <n>\n  ```\n"
    expect_equal(commands(text), [["echo", MODEL, "7"]])
