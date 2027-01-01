"""Tests that the scheduled live re-run's job body calls the real commands safely (issue #8325)."""

from __future__ import annotations

import re
import shlex
from typing import TYPE_CHECKING

import pytest

from scripts.factory import improvement_loop
from tests.eval.model_watch_helpers import REPO, mw, mwi
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    import argparse

JOB = REPO / "evals" / "model-watch" / "scheduled-live-run.md"
README = REPO / "evals" / "model-watch" / "README.md"
MODEL = "claude-opus-9-1"
CLAIM = "model-watch-live-rerun"
PRECHECK = "model-watch-live-precheck"
SKILL_DIR = REPO / ".claude"


def commands(text: str) -> list[list[str]]:
    """Read each command in a bash block, with the placeholders filled in.

    Returns:
        One argv per command line, without the host's queue prefix.
    """
    blocks = re.findall(r"^ *```bash\n(.*?)^ *```", text, flags=re.DOTALL | re.MULTILINE)
    filled = "\n".join(blocks).replace("<id>", MODEL).replace("<n>", "7").replace("HEAVY ", "")
    filled = filled.replace("<worktree>", "/w")
    return [shlex.split(line) for line in filled.splitlines() if line.strip()]


COMMANDS = commands(JOB.read_text(encoding="utf-8"))
CHECKS = [argv for argv in COMMANDS if "scripts/eval/model_watch.py" in argv]
COMMENTS = [argv for argv in COMMANDS if any("post_issue_comment.py" in part for part in argv)]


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
    expect(parsed[0].out_dir != parsed[1].out_dir, "a smoke report must not pass for the result")


def test_no_live_command_files_issues_or_uses_the_metered_transport() -> None:
    for argv in CHECKS:
        expect("--file-issues" not in argv, f"the watch issue exists already: {argv}")
        expect("EVAL_PROVIDER=claude-cli" in argv, f"no subscription transport: {argv}")


def test_the_claim_comes_after_the_smoke_check_and_before_the_full_run() -> None:
    order = [
        position("list_issues.py"),
        position("get_issue_comments.py"),
        position("--smoke"),
        position("post_issue_comment.py", "claim.md"),
        position("job-start", f"--name model-watch-{MODEL} "),
        position("post_issue_comment.py", "result.md"),
    ]
    expect_equal(order, sorted(order))


def test_each_model_run_is_a_job_because_the_queue_can_outlast_a_command() -> None:
    for argv in CHECKS:
        expect("job-start" in argv, f"a harness time limit can stop this: {argv}")


def test_the_checkout_is_checked_before_it_moves() -> None:
    order = [
        position("git rev-parse --show-toplevel"),
        position("git symbolic-ref"),
        position("git status"),
        position("git switch"),
    ]
    expect_equal(order, sorted(order))


def test_only_the_claim_refuses_to_replace_a_comment() -> None:
    found = [(value(argv, "--marker"), "--update-if-exists" in argv) for argv in COMMENTS]
    expect_equal(found, [(PRECHECK, True), (CLAIM, False), (CLAIM, True)])


def test_the_job_looks_for_the_issues_that_the_watch_files() -> None:
    listing = COMMANDS[position("list_issues.py")]
    expect_equal(value(listing, "--label"), mwi.ISSUE_LABEL)
    expect_equal(value(listing, "--state"), "open")
    text = JOB.read_text(encoding="utf-8")
    expect_in(f"{mwi.ISSUE_TITLE_PREFIX}<id>", text)
    expect_in(f"<!-- {CLAIM} -->", text)


def test_every_script_the_job_names_exists() -> None:
    for argv in COMMANDS:
        for part in argv:
            if part.endswith(".py"):
                base = SKILL_DIR if part.startswith("skills/") else REPO
                expect((base / part).is_file(), f"missing script: {part}")


def test_the_job_commands_parse_with_the_real_parser() -> None:
    full, smoke = f"model-watch-{MODEL}", f"model-watch-smoke-{MODEL}"
    names = []
    for argv in COMMANDS:
        if "scripts/factory/improvement_loop.py" in argv:
            start = argv.index("scripts/factory/improvement_loop.py") + 1
            names.append(improvement_loop.build_parser().parse_args(argv[start:]).name)
    expect_equal(names, [full, smoke, smoke, full, full])


@pytest.mark.parametrize("marker", ["--live", "--smoke", "model_watch.py"])
def test_the_task_prompt_points_to_the_job_body_and_runs_nothing_itself(marker: str) -> None:
    prompt = re.search(r"```text\n(.*?)```", README.read_text(encoding="utf-8"), re.DOTALL)
    text = prompt.group(1) if prompt else ""
    expect_in(f"origin/main:{JOB.relative_to(REPO).as_posix()}", text)
    expect(marker not in text, f"a second copy of the job can go stale: {marker}")


def test_commands_ignores_text_outside_a_bash_block() -> None:
    text = "`rm x`\n```text\necho no\n```\n  ```bash\n  HEAVY echo <id> <n>\n  ```\n"
    expect_equal(commands(text), [["echo", MODEL, "7"]])
